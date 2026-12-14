"""Stage 2D transactional importer for vendors, onboarding applications, offers, and inventory."""

import hashlib
from collections import Counter

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.catalog.models import (
    Inventory,
    ModerationStatus,
    OfferStatus,
    Product,
    ProductMedia,
    ProductVariant,
    StockMovement,
    VendorOffer,
)
from apps.catalog.offer_services import (
    archive_vendor_offer,
    create_vendor_offer,
    moderate_vendor_offer,
)
from apps.shipping.models import VendorShippingProfile
from apps.shipping.services import upsert_vendor_shipping_profile
from apps.vendors.models import (
    ApplicationStatus,
    DocumentType,
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
    VendorMembership,
    VendorStatus,
)
from apps.vendors.services import (
    approve_vendor_application,
    create_vendor_application,
    reject_vendor_application,
    request_application_information,
    start_application_review,
    submit_vendor_application,
    suspend_vendor,
    upload_application_document,
)

from .catalog_importer import default_staging_bundle_dir, verify_and_load_staging_bundle
from .manifest import load_and_validate_manifest
from .models import (
    BatchStatus,
    DemoEntityType,
    DemoImportBatch,
    DemoImportRecord,
    SourceClassification,
)
from .safety import (
    compute_inventory_digest,
    compute_user_digest,
    compute_vendor_application_digest,
    compute_vendor_digest,
    compute_vendor_membership_digest,
    compute_vendor_offer_digest,
    compute_vendor_shipping_profile_digest,
    demo_dry_run_context,
    verify_demo_database_identity,
)
from .vendor_data import (
    build_commercial_vendor_specs,
    build_deterministic_offer_plan,
    build_onboarding_applicant_specs,
    build_synthetic_kyc_pdf_bytes,
)

User = get_user_model()


class VendorOfferImportError(Exception):
    """Raised when Stage 2D preflight, DB safety, manifest, or service rules fail."""


def _register(
    *,
    batch,
    entity_type,
    external_id,
    instance,
    payload_sha256,
    media_relative_path="",
):
    return DemoImportRecord.objects.create(
        batch=batch,
        entity_type=entity_type,
        external_id=external_id,
        target_app_label=instance._meta.app_label,
        target_model=instance._meta.model_name,
        target_public_id=getattr(instance, "public_id", None),
        target_pk=str(instance.pk),
        is_owned_by_batch=True,
        classification=SourceClassification.SYNTHETIC,
        source_name="ClickBuy Stage 2D Synthetic Vendor & Offer Generator",
        source_url="",
        metadata_license="Internal project-generated synthetic data",
        image_license="",
        attribution_text="",
        media_relative_path=media_relative_path[:500],
        payload_sha256=payload_sha256,
    )


def _static_sha(label):
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _create_verified_customer_user(*, email, full_name, phone_number, customer_role):
    """Create verified customer account cleanly inside CLI seeder without touching public API."""
    normalized_email = User.objects.normalize_email(email)
    user = User.objects.create_user(
        email=normalized_email,
        password="DemoSeller#2026!ClickBuy",
        full_name=full_name,
        is_email_verified=True,
        email_verified_at=timezone.now(),
        is_staff=False,
        is_superuser=False,
    )
    profile = CustomerProfile.objects.create(user=user, phone_number=phone_number)
    user_role = UserRole.objects.create(user=user, role=customer_role)
    return user, profile, user_role


def _cleanup_private_files(file_entries):
    for storage, path in file_entries:
        if path and storage.exists(path):
            storage.delete(path)


def _load_stage2c_approved_products(batch, bundle):
    """Fetch 660 Stage 2C batch-owned approved products and variants ordered cleanly."""
    prod_recs = list(
        DemoImportRecord.objects.filter(
            batch=batch,
            entity_type=DemoEntityType.PRODUCT,
            is_owned_by_batch=True,
        )
    )
    if len(prod_recs) != 700:
        raise VendorOfferImportError(
            f"Expected 700 Stage 2C demo products in batch '{batch.batch_id}', "
            f"found {len(prod_recs)}."
        )

    rec_by_pk = {int(r.target_pk): r for r in prod_recs}
    staged_by_ext = {p["external_id"]: p for p in bundle["products"]}
    staged_price_map = {p["external_id"]: p["reference_price_inr"] for p in bundle["products"]}

    db_products = list(
        Product.objects.select_related("category__parent", "brand")
        .prefetch_related("variants")
        .filter(
            pk__in=rec_by_pk.keys(), moderation_status=ModerationStatus.APPROVED, is_active=True
        )
        .order_by("slug")
    )
    if len(db_products) != 660:
        raise VendorOfferImportError(
            f"Expected 660 approved offer-bearing products in Stage 2C batch, "
            f"found {len(db_products)}."
        )

    approved_payload = []
    for prod in db_products:
        rec = rec_by_pk[prod.pk]
        staged_doc = staged_by_ext[rec.external_id]
        active_variants = sorted(
            [v for v in prod.variants.all() if v.is_active],
            key=lambda v: (not v.is_default, v.id),
        )
        if not active_variants:
            raise VendorOfferImportError(f"Approved product '{prod.slug}' has no active variants.")
        approved_payload.append(
            {
                "id": prod.id,
                "slug": prod.slug,
                "external_id": rec.external_id,
                "root_category_slug": prod.category.parent.slug
                if prod.category.parent_id
                else prod.category.slug,
                "category_slug": prod.category.slug,
                "planned_offer_count": staged_doc["planned_offer_count"],
                "variants": active_variants,
            }
        )

    return approved_payload, staged_price_map


def _validate_in_progress_resumption(
    *,
    batch,
    manifest_version,
    manifest_sha256,
    approved_products,
    vendor_specs,
    applicant_specs,
    staged_price_map,
):
    """
    Validate strict preconditions before resuming an interrupted ``IN_PROGRESS`` batch.

    Ensures Stage 2C completed, every Stage 2C and Stage 2D owned registry record resolves
    cleanly to its live database row, and existing vendor/offer records are reusable.
    """
    if batch.manifest_version != manifest_version or batch.manifest_sha256 != manifest_sha256:
        raise VendorOfferImportError(
            f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': manifest version/digest mismatch."
        )

    summary = batch.summary_json or {}
    if (
        not isinstance(summary, dict)
        or "lifecycle_counts" not in summary
        or summary.get("batch_id") != batch.batch_id
        or summary.get("manifest_version") != manifest_version
        or summary.get("manifest_sha256") != manifest_sha256
    ):
        raise VendorOfferImportError(
            f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': "
            "missing completed Stage 2C summary metadata."
        )

    stage2c_checks = (
        (DemoEntityType.PRODUCT, Product, 700),
        (DemoEntityType.PRODUCT_VARIANT, ProductVariant, 1145),
        (DemoEntityType.PRODUCT_MEDIA, ProductMedia, 700),
    )
    for entity_type, model_cls, expected_count in stage2c_checks:
        pks = [
            int(pk)
            for pk in DemoImportRecord.objects.filter(
                batch=batch, entity_type=entity_type, is_owned_by_batch=True
            ).values_list("target_pk", flat=True)
        ]
        if len(pks) != expected_count:
            raise VendorOfferImportError(
                f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': expected {expected_count} "
                f"Stage 2C '{entity_type}' registry records, found {len(pks)}."
            )
        live_count = model_cls.objects.filter(pk__in=pks).count()
        if live_count != expected_count:
            raise VendorOfferImportError(
                f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': Stage 2C '{entity_type}' "
                f"reconciliation mismatch ({live_count} live rows for {expected_count} records)."
            )

    stage2d_models = {
        DemoEntityType.USER: User,
        DemoEntityType.CUSTOMER_PROFILE: CustomerProfile,
        DemoEntityType.USER_ROLE: UserRole,
        DemoEntityType.VENDOR_APPLICATION: VendorApplication,
        DemoEntityType.VENDOR_APPLICATION_DOCUMENT: VendorApplicationDocument,
        DemoEntityType.VENDOR_APPLICATION_HISTORY: VendorApplicationHistory,
        DemoEntityType.VENDOR: Vendor,
        DemoEntityType.VENDOR_MEMBERSHIP: VendorMembership,
        DemoEntityType.VENDOR_SHIPPING_PROFILE: VendorShippingProfile,
        DemoEntityType.VENDOR_OFFER: VendorOffer,
        DemoEntityType.INVENTORY: Inventory,
        DemoEntityType.STOCK_MOVEMENT: StockMovement,
    }
    owned_stage2d_recs = list(
        DemoImportRecord.objects.filter(
            batch=batch,
            entity_type__in=stage2d_models.keys(),
            is_owned_by_batch=True,
        )
    )
    recs_by_type = {}
    for rec in owned_stage2d_recs:
        recs_by_type.setdefault(rec.entity_type, []).append(rec)

    existing_ext_ids = {}
    for entity_type, model_cls in stage2d_models.items():
        type_recs = recs_by_type.get(entity_type, [])
        if not type_recs:
            existing_ext_ids[entity_type] = set()
            continue
        rec_pks = {int(r.target_pk) for r in type_recs}
        live_pks = set(model_cls.objects.filter(pk__in=rec_pks).values_list("pk", flat=True))
        if len(live_pks) != len(rec_pks):
            missing = sorted(rec_pks - live_pks)[:5]
            raise VendorOfferImportError(
                f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': registry reconciliation "
                f"failed for '{entity_type}' (missing DB PKs: {missing})."
            )
        existing_ext_ids[entity_type] = {r.external_id for r in type_recs}

    expected_vendor_exts = {v["external_id"] for v in vendor_specs}
    existing_vendor_exts = existing_ext_ids[DemoEntityType.VENDOR]
    unexpected_vendors = existing_vendor_exts - expected_vendor_exts
    if unexpected_vendors:
        raise VendorOfferImportError(
            f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': unexpected vendor external_ids "
            f"{sorted(unexpected_vendors)[:5]}."
        )
    for vext in existing_vendor_exts:
        for req_type, req_ext in (
            (DemoEntityType.USER, f"{vext}-user"),
            (DemoEntityType.CUSTOMER_PROFILE, f"{vext}-profile"),
            (DemoEntityType.USER_ROLE, f"{vext}-custrole"),
            (DemoEntityType.VENDOR_APPLICATION, f"{vext}-app"),
            (DemoEntityType.VENDOR_APPLICATION_DOCUMENT, f"{vext}-doc"),
            (DemoEntityType.VENDOR_MEMBERSHIP, f"{vext}-owner-mem"),
            (DemoEntityType.VENDOR_SHIPPING_PROFILE, f"{vext}-ship"),
        ):
            if req_ext not in existing_ext_ids[req_type]:
                raise VendorOfferImportError(
                    f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': incomplete Stage 2D "
                    f"vendor dependency '{req_ext}' for '{vext}'."
                )

    expected_app_exts = {a["external_id"] for a in applicant_specs}
    for app_ext in existing_ext_ids[DemoEntityType.VENDOR_APPLICATION]:
        if not app_ext.endswith("-app") and app_ext not in expected_app_exts:
            raise VendorOfferImportError(
                f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': unexpected application "
                f"external_id '{app_ext}'."
            )

    expected_offer_exts = {
        o["external_id"]
        for o in build_deterministic_offer_plan(vendor_specs, approved_products, staged_price_map)
    }
    existing_offer_exts = existing_ext_ids[DemoEntityType.VENDOR_OFFER]
    if existing_offer_exts - expected_offer_exts:
        raise VendorOfferImportError(
            f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': unexpected offer external_ids."
        )
    for oext in existing_offer_exts:
        if f"{oext}-inv" not in existing_ext_ids[DemoEntityType.INVENTORY]:
            raise VendorOfferImportError(
                f"Cannot resume IN_PROGRESS batch '{batch.batch_id}': missing inventory registry "
                f"record for '{oext}'."
            )


def import_demo_vendors_and_offers(
    *,
    manifest_path=None,
    architecture_doc_path=None,
    staging_dir=None,
    batch_id=None,
    dry_run=True,
    confirm_demo_import=False,
    allow_manifest_upgrade=False,
    fail_after_offer_count=None,
):
    """
    Execute Stage 2D: provision 100 vendors, 6 onboarding applicants, 1,000 offers, and inventory.
    """
    db_identity = verify_demo_database_identity()

    if not dry_run and not confirm_demo_import:
        raise VendorOfferImportError(
            "Explicit confirmation required for persistent Stage 2D import: "
            "pass --confirm-demo-import (or run with --dry-run)."
        )

    validated = load_and_validate_manifest(
        manifest_path=manifest_path,
        architecture_doc_path=architecture_doc_path,
    )
    resolved_batch_id = batch_id or validated["batch_id"]
    manifest_version = validated["manifest_version"]
    manifest_sha256 = validated["manifest_sha256"]

    batch = DemoImportBatch.objects.filter(batch_id=resolved_batch_id).first()
    if batch is None:
        raise VendorOfferImportError(
            f"DemoImportBatch '{resolved_batch_id}' not found. Run Stage 2A & Stage 2C first."
        )
    was_in_progress = batch.status == BatchStatus.IN_PROGRESS
    if batch.status not in (
        BatchStatus.COMPLETED,
        BatchStatus.PARTIAL,
        BatchStatus.IN_PROGRESS,
    ):
        raise VendorOfferImportError(
            f"DemoImportBatch '{resolved_batch_id}' must complete Stage 2C first "
            f"(current status='{batch.status}')."
        )
    if was_in_progress and allow_manifest_upgrade:
        raise VendorOfferImportError(
            "Cannot pass --allow-manifest-upgrade while recovering "
            f"IN_PROGRESS batch '{resolved_batch_id}'."
        )
    if not allow_manifest_upgrade and (
        batch.manifest_version != manifest_version or batch.manifest_sha256 != manifest_sha256
    ):
        raise VendorOfferImportError(
            f"Batch '{resolved_batch_id}' version/digest mismatch; refusing silent upgrade."
        )

    resolved_stage_dir = staging_dir or default_staging_bundle_dir(
        batch_id=resolved_batch_id,
        manifest_version=manifest_version,
    )
    bundle = verify_and_load_staging_bundle(resolved_stage_dir)
    if bundle["summary"].get("manifest_sha256") != manifest_sha256:
        raise VendorOfferImportError("Staging bundle manifest_sha256 does not match manifest.")

    customer_role = Role.objects.filter(
        code="registered_customer", scope=RBACScope.CUSTOMER, is_active=True
    ).first()
    if customer_role is None:
        raise VendorOfferImportError("System 'registered_customer' RBAC role is not configured.")

    approved_products, staged_price_map = _load_stage2c_approved_products(batch, bundle)
    vendor_specs = build_commercial_vendor_specs(
        manifest_path=manifest_path,
        architecture_doc_path=architecture_doc_path,
    )
    applicant_specs = build_onboarding_applicant_specs()

    if was_in_progress:
        _validate_in_progress_resumption(
            batch=batch,
            manifest_version=manifest_version,
            manifest_sha256=manifest_sha256,
            approved_products=approved_products,
            vendor_specs=vendor_specs,
            applicant_specs=applicant_specs,
            staged_price_map=staged_price_map,
        )

    counts = Counter()
    conflicts = []
    manual_edits_preserved = []

    with demo_dry_run_context(dry_run=dry_run):
        batch.status = BatchStatus.IN_PROGRESS
        if allow_manifest_upgrade:
            batch.manifest_version = manifest_version
            batch.manifest_sha256 = manifest_sha256
        batch.save(update_fields=["status", "manifest_version", "manifest_sha256", "updated_at"])

        vendors_by_ext = {}
        try:
            # 1. Provision 100 fictional marketplace sellers (initially APPROVED)
            for vspec in vendor_specs:
                vext = vspec["external_id"]
                existing_vrec = DemoImportRecord.objects.filter(
                    batch=batch,
                    entity_type=DemoEntityType.VENDOR,
                    external_id=vext,
                ).first()
                if existing_vrec is not None:
                    live_vendor = Vendor.objects.filter(pk=existing_vrec.target_pk).first()
                    if live_vendor is not None:
                        if compute_vendor_digest(live_vendor) != existing_vrec.payload_sha256:
                            counts["vendors_skipped_manual_edit"] += 1
                            manual_edits_preserved.append(
                                {"entity_type": "vendor", "external_id": vext}
                            )
                        else:
                            counts["vendors_reused_unchanged"] += 1
                        vendors_by_ext[vext] = live_vendor
                        continue
                    DemoImportRecord.objects.filter(
                        batch=batch, external_id__startswith=vext
                    ).delete()

                if (
                    Vendor.objects.filter(slug=vspec["application"]["desired_slug"]).exists()
                    or User.objects.filter(email=vspec["owner_email"]).exists()
                ):
                    counts["conflicted"] += 1
                    conflicts.append(
                        {
                            "external_id": vext,
                            "reason": "Pre-existing non-batch Vendor slug or owner email.",
                        }
                    )
                    continue

                priv_files = []
                try:
                    with transaction.atomic():
                        user, profile, urole = _create_verified_customer_user(
                            email=vspec["owner_email"],
                            full_name=vspec["owner_full_name"],
                            phone_number=vspec["owner_phone"],
                            customer_role=customer_role,
                        )
                        app_dto = create_vendor_application(applicant=user, **vspec["application"])
                        pdf_bytes = build_synthetic_kyc_pdf_bytes(
                            vspec["application"]["registration_number"]
                        )
                        doc = upload_application_document(
                            applicant=user,
                            application_uuid=app_dto.public_id,
                            document_type=DocumentType.BUSINESS_REGISTRATION,
                            uploaded_file=SimpleUploadedFile(
                                f"synthetic_{vext}.pdf",
                                pdf_bytes,
                                content_type="application/pdf",
                            ),
                        )
                        priv_files.append((doc.file.storage, doc.file.name))

                        submit_vendor_application(
                            applicant=user, application_uuid=app_dto.public_id
                        )
                        start_application_review(
                            admin_user=None, application_uuid=app_dto.public_id
                        )
                        approved_dto = approve_vendor_application(
                            admin_user=None, application_uuid=app_dto.public_id
                        )

                        app_obj = VendorApplication.objects.select_related(
                            "applicant", "approved_vendor"
                        ).get(public_id=approved_dto.public_id)
                        vendor = app_obj.approved_vendor
                        membership = VendorMembership.objects.select_related(
                            "user", "vendor", "role"
                        ).get(user=user, vendor=vendor)
                        ship_prof = upsert_vendor_shipping_profile(
                            vendor=vendor,
                            actor=None,
                            data=vspec["shipping_profile"],
                        )

                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.USER,
                            external_id=f"{vext}-user",
                            instance=user,
                            payload_sha256=compute_user_digest(user),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.CUSTOMER_PROFILE,
                            external_id=f"{vext}-profile",
                            instance=profile,
                            payload_sha256=_static_sha(f"{vext}-profile:{profile.pk}"),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.USER_ROLE,
                            external_id=f"{vext}-custrole",
                            instance=urole,
                            payload_sha256=_static_sha(f"{vext}-custrole:{urole.pk}"),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR_APPLICATION,
                            external_id=f"{vext}-app",
                            instance=app_obj,
                            payload_sha256=compute_vendor_application_digest(app_obj),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR_APPLICATION_DOCUMENT,
                            external_id=f"{vext}-doc",
                            instance=doc,
                            payload_sha256=_static_sha(f"{vext}-doc:{doc.pk}"),
                            media_relative_path=doc.file.name,
                        )
                        for h_idx, hist in enumerate(app_obj.history.order_by("id")):
                            _register(
                                batch=batch,
                                entity_type=DemoEntityType.VENDOR_APPLICATION_HISTORY,
                                external_id=f"{vext}-apphist-{h_idx + 1}",
                                instance=hist,
                                payload_sha256=_static_sha(f"{vext}-hist:{hist.pk}"),
                            )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR,
                            external_id=vext,
                            instance=vendor,
                            payload_sha256=compute_vendor_digest(vendor),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR_MEMBERSHIP,
                            external_id=f"{vext}-owner-mem",
                            instance=membership,
                            payload_sha256=compute_vendor_membership_digest(membership),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR_SHIPPING_PROFILE,
                            external_id=f"{vext}-ship",
                            instance=ship_prof,
                            payload_sha256=compute_vendor_shipping_profile_digest(ship_prof),
                        )
                        vendors_by_ext[vext] = vendor
                        counts["vendors_created"] += 1
                except Exception:
                    _cleanup_private_files(priv_files)
                    raise

            # 2. Create 6 onboarding-only applicants (4 awaiting review + 2 rejected; 0 Vendor rows)
            for aspec in applicant_specs:
                aext = aspec["external_id"]
                existing_arec = DemoImportRecord.objects.filter(
                    batch=batch,
                    entity_type=DemoEntityType.VENDOR_APPLICATION,
                    external_id=aext,
                ).first()
                if existing_arec is not None:
                    live_app = (
                        VendorApplication.objects.select_related("applicant")
                        .filter(pk=existing_arec.target_pk)
                        .first()
                    )
                    if live_app is not None:
                        if (
                            compute_vendor_application_digest(live_app)
                            != existing_arec.payload_sha256
                        ):
                            counts["applications_skipped_manual_edit"] += 1
                            manual_edits_preserved.append(
                                {"entity_type": "vendor_application", "external_id": aext}
                            )
                        else:
                            counts["applications_reused_unchanged"] += 1
                        continue
                    DemoImportRecord.objects.filter(
                        batch=batch, external_id__startswith=aext
                    ).delete()

                if User.objects.filter(email=aspec["applicant_email"]).exists():
                    counts["conflicted"] += 1
                    conflicts.append(
                        {"external_id": aext, "reason": "Pre-existing non-batch applicant email."}
                    )
                    continue

                priv_files = []
                try:
                    with transaction.atomic():
                        app_user, app_prof, app_role = _create_verified_customer_user(
                            email=aspec["applicant_email"],
                            full_name=aspec["applicant_full_name"],
                            phone_number=aspec["applicant_phone"],
                            customer_role=customer_role,
                        )
                        app_dto = create_vendor_application(
                            applicant=app_user, **aspec["application"]
                        )
                        pdf_bytes = build_synthetic_kyc_pdf_bytes(
                            aspec["application"]["registration_number"]
                        )
                        doc = upload_application_document(
                            applicant=app_user,
                            application_uuid=app_dto.public_id,
                            document_type=DocumentType.BUSINESS_REGISTRATION,
                            uploaded_file=SimpleUploadedFile(
                                f"synthetic_{aext}.pdf",
                                pdf_bytes,
                                content_type="application/pdf",
                            ),
                        )
                        priv_files.append((doc.file.storage, doc.file.name))
                        submit_vendor_application(
                            applicant=app_user, application_uuid=app_dto.public_id
                        )
                        t_status = aspec["target_status"]
                        if t_status == ApplicationStatus.UNDER_REVIEW:
                            start_application_review(
                                admin_user=None, application_uuid=app_dto.public_id
                            )
                        elif t_status == ApplicationStatus.INFO_REQUESTED:
                            request_application_information(
                                admin_user=None,
                                application_uuid=app_dto.public_id,
                                message=aspec["action_note"],
                            )
                        elif t_status == ApplicationStatus.REJECTED:
                            start_application_review(
                                admin_user=None, application_uuid=app_dto.public_id
                            )
                            reject_vendor_application(
                                admin_user=None,
                                application_uuid=app_dto.public_id,
                                rejection_reason=aspec["action_note"],
                            )

                        app_obj = VendorApplication.objects.select_related(
                            "applicant", "approved_vendor"
                        ).get(public_id=app_dto.public_id)

                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.USER,
                            external_id=f"{aext}-user",
                            instance=app_user,
                            payload_sha256=compute_user_digest(app_user),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.CUSTOMER_PROFILE,
                            external_id=f"{aext}-profile",
                            instance=app_prof,
                            payload_sha256=_static_sha(f"{aext}-profile:{app_prof.pk}"),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.USER_ROLE,
                            external_id=f"{aext}-custrole",
                            instance=app_role,
                            payload_sha256=_static_sha(f"{aext}-custrole:{app_role.pk}"),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR_APPLICATION,
                            external_id=aext,
                            instance=app_obj,
                            payload_sha256=compute_vendor_application_digest(app_obj),
                        )
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.VENDOR_APPLICATION_DOCUMENT,
                            external_id=f"{aext}-doc",
                            instance=doc,
                            payload_sha256=_static_sha(f"{aext}-doc:{doc.pk}"),
                            media_relative_path=doc.file.name,
                        )
                        for h_idx, hist in enumerate(app_obj.history.order_by("id")):
                            _register(
                                batch=batch,
                                entity_type=DemoEntityType.VENDOR_APPLICATION_HISTORY,
                                external_id=f"{aext}-apphist-{h_idx + 1}",
                                instance=hist,
                                payload_sha256=_static_sha(f"{aext}-hist:{hist.pk}"),
                            )
                        counts["applications_created"] += 1
                except Exception:
                    _cleanup_private_files(priv_files)
                    raise

            # 3. Create exact 1,000 offers across 660 approved products (while vendors APPROVED)
            offer_plan = build_deterministic_offer_plan(
                vendor_specs, approved_products, staged_price_map
            )
            offers_created_this_run = 0
            offers_by_vendor_ext = {}

            for assign in offer_plan:
                oext = assign["external_id"]
                vext = assign["vendor_external_id"]
                vendor = vendors_by_ext.get(vext)
                if vendor is None:
                    continue

                existing_orec = DemoImportRecord.objects.filter(
                    batch=batch,
                    entity_type=DemoEntityType.VENDOR_OFFER,
                    external_id=oext,
                ).first()
                if existing_orec is not None:
                    live_offer = (
                        VendorOffer.objects.select_related("vendor", "product_variant", "inventory")
                        .filter(pk=existing_orec.target_pk)
                        .first()
                    )
                    if live_offer is not None:
                        offers_by_vendor_ext.setdefault(vext, []).append(live_offer)
                        if compute_vendor_offer_digest(live_offer) != existing_orec.payload_sha256:
                            counts["offers_skipped_manual_edit"] += 1
                            manual_edits_preserved.append(
                                {"entity_type": "vendor_offer", "external_id": oext}
                            )
                        else:
                            counts["offers_reused_unchanged"] += 1
                        continue
                    DemoImportRecord.objects.filter(
                        batch=batch, external_id__startswith=oext
                    ).delete()

                if (
                    fail_after_offer_count is not None
                    and offers_created_this_run >= fail_after_offer_count
                ):
                    raise VendorOfferImportError("Simulated Stage 2D offer import interruption.")

                with transaction.atomic():
                    init_status = (
                        OfferStatus.DRAFT
                        if assign["target_status"] == "archived"
                        else (
                            OfferStatus.ACTIVE
                            if assign["target_status"] == "suspended"
                            else assign["target_status"]
                        )
                    )
                    offer_obj = create_vendor_offer(
                        vendor=vendor,
                        actor=None,
                        data={
                            "product_variant": assign["variant"],
                            "vendor_sku": assign["vendor_sku"],
                            "price": assign["price"],
                            "compare_at_price": assign["compare_at_price"],
                            "currency": "INR",
                            "handling_time_days": assign["handling_time_days"],
                            "min_order_qty": assign["min_order_qty"],
                            "max_order_qty": assign["max_order_qty"],
                            "status": init_status,
                            "initial_quantity": assign["initial_quantity"],
                            "low_stock_threshold": assign["low_stock_threshold"],
                        },
                    )
                    if assign["target_status"] == "archived":
                        offer_obj = archive_vendor_offer(
                            vendor=vendor, actor=None, offer_uuid=offer_obj.public_id
                        )

                    offer_obj = VendorOffer.objects.select_related(
                        "vendor", "product_variant", "inventory"
                    ).get(pk=offer_obj.pk)
                    inventory = offer_obj.inventory

                    _register(
                        batch=batch,
                        entity_type=DemoEntityType.VENDOR_OFFER,
                        external_id=oext,
                        instance=offer_obj,
                        payload_sha256=compute_vendor_offer_digest(offer_obj),
                    )
                    _register(
                        batch=batch,
                        entity_type=DemoEntityType.INVENTORY,
                        external_id=f"{oext}-inv",
                        instance=inventory,
                        payload_sha256=compute_inventory_digest(inventory),
                    )
                    for m_idx, mov in enumerate(
                        StockMovement.objects.filter(inventory=inventory).order_by("id")
                    ):
                        _register(
                            batch=batch,
                            entity_type=DemoEntityType.STOCK_MOVEMENT,
                            external_id=f"{oext}-mov-{m_idx + 1}",
                            instance=mov,
                            payload_sha256=_static_sha(
                                f"{oext}-mov:{mov.pk}:{mov.movement_type}:{mov.quantity_delta}"
                            ),
                        )

                    offers_by_vendor_ext.setdefault(vext, []).append(offer_obj)
                    offers_created_this_run += 1
                    counts["offers_created"] += 1

            # 4. Suspend the 2 designated vendors and consistently suspend their 20 offers
            for vspec in vendor_specs:
                if not vspec["post_import_suspend"]:
                    continue
                vext = vspec["external_id"]
                vendor = vendors_by_ext.get(vext)
                if vendor is None:
                    continue
                vendor.refresh_from_db()
                v_rec = DemoImportRecord.objects.filter(
                    batch=batch, entity_type=DemoEntityType.VENDOR, external_id=vext
                ).first()
                if vendor.status == VendorStatus.APPROVED and v_rec is not None:
                    with transaction.atomic():
                        vendor = suspend_vendor(
                            admin_user=None,
                            vendor_uuid=vendor.public_id,
                            reason="Synthetic QA vendor suspension test case (2 of 100 vendors).",
                        )
                        v_rec.payload_sha256 = compute_vendor_digest(vendor)
                        v_rec.save(update_fields=["payload_sha256", "updated_at"])
                        counts["vendors_suspended"] += 1

                        for off in offers_by_vendor_ext.get(vext, []):
                            off.refresh_from_db()
                            if off.status != OfferStatus.SUSPENDED:
                                updated_off = moderate_vendor_offer(
                                    admin_user=None,
                                    offer_uuid=off.public_id,
                                    action="suspend",
                                    reason="Vendor organization suspended.",
                                )
                                o_rec = DemoImportRecord.objects.filter(
                                    batch=batch,
                                    entity_type=DemoEntityType.VENDOR_OFFER,
                                    target_pk=str(updated_off.pk),
                                ).first()
                                if o_rec is not None:
                                    o_rec.payload_sha256 = compute_vendor_offer_digest(updated_off)
                                    o_rec.save(update_fields=["payload_sha256", "updated_at"])
                                for ml_idx, mlog in enumerate(
                                    updated_off.moderation_logs.order_by("id")
                                ):
                                    _register(
                                        batch=batch,
                                        entity_type=DemoEntityType.CATALOG_MODERATION_LOG,
                                        external_id=f"{o_rec.external_id}-modlog-{ml_idx + 1}",
                                        instance=mlog,
                                        payload_sha256=_static_sha(
                                            f"{updated_off.vendor_sku}:{mlog.action}:{mlog.to_status}"
                                        ),
                                    )
                                counts["offers_suspended_with_vendor"] += 1

        except Exception:
            batch.status = BatchStatus.PARTIAL
            batch.save(update_fields=["status", "updated_at"])
            raise

        # Compute final batch-scoped verification report directly from DB
        batch_vendor_pks = [
            int(pk)
            for pk in DemoImportRecord.objects.filter(
                batch=batch, entity_type=DemoEntityType.VENDOR, is_owned_by_batch=True
            ).values_list("target_pk", flat=True)
        ]
        batch_offer_pks = [
            int(pk)
            for pk in DemoImportRecord.objects.filter(
                batch=batch, entity_type=DemoEntityType.VENDOR_OFFER, is_owned_by_batch=True
            ).values_list("target_pk", flat=True)
        ]
        batch_app_pks = [
            int(pk)
            for pk in DemoImportRecord.objects.filter(
                batch=batch,
                entity_type=DemoEntityType.VENDOR_APPLICATION,
                is_owned_by_batch=True,
            ).values_list("target_pk", flat=True)
        ]

        vendor_status_counts = Counter(
            Vendor.objects.filter(pk__in=batch_vendor_pks).values_list("status", flat=True)
        )
        offer_status_counts = Counter(
            VendorOffer.objects.filter(pk__in=batch_offer_pks).values_list("status", flat=True)
        )
        app_status_counts = Counter(
            VendorApplication.objects.filter(pk__in=batch_app_pks).values_list("status", flat=True)
        )
        active_in_stock = Inventory.objects.filter(
            vendor_offer_id__in=batch_offer_pks,
            vendor_offer__status=OfferStatus.ACTIVE,
            quantity_on_hand__gt=0,
        ).count()
        active_zero_stock = Inventory.objects.filter(
            vendor_offer_id__in=batch_offer_pks,
            vendor_offer__status=OfferStatus.ACTIVE,
            quantity_on_hand=0,
        ).count()

        summary = {
            "batch_id": resolved_batch_id,
            "manifest_version": manifest_version,
            "manifest_sha256": manifest_sha256,
            "dry_run": dry_run,
            "db_identity": db_identity,
            "counts": dict(counts),
            "vendor_status_counts": dict(sorted(vendor_status_counts.items())),
            "application_status_counts": dict(sorted(app_status_counts.items())),
            "offer_status_counts": dict(sorted(offer_status_counts.items())),
            "active_offer_stock_split": {
                "in_stock": active_in_stock,
                "out_of_stock": active_zero_stock,
            },
            "inventory_count": Inventory.objects.filter(
                vendor_offer_id__in=batch_offer_pks
            ).count(),
            "stock_movement_count": StockMovement.objects.filter(
                inventory__vendor_offer_id__in=batch_offer_pks
            ).count(),
            "conflicts": conflicts,
            "manual_edits_preserved": manual_edits_preserved,
        }

        batch.status = BatchStatus.PARTIAL if counts["conflicted"] > 0 else BatchStatus.COMPLETED
        batch.completed_at = timezone.now()
        batch.summary_json = {**(batch.summary_json or {}), "stage_2d": summary}
        batch.save(update_fields=["status", "completed_at", "summary_json", "updated_at"])

    return summary
