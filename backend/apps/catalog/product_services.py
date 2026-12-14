"""Services for canonical Product, ProductVariant, ProductMedia, and Moderation workflows."""

from django.contrib.postgres.search import SearchVector
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q, Value
from django.utils import timezone

from common.audit import record_audit_log
from common.i18n import resolve_locale_value

from .models import (
    CatalogModerationLog,
    ModerationStatus,
    Product,
    ProductMedia,
    ProductVariant,
    compute_attribute_signature,
    normalize_product_title,
)
from .selectors import get_admin_product, get_vendor_product_proposal
from .services import CatalogServiceError, validate_category_attribute_values
from .validators import validate_product_image

VENDOR_EDITABLE_PROPOSAL_STATUSES = {
    ModerationStatus.DRAFT,
    ModerationStatus.CHANGES_REQUESTED,
}


def _record_moderation_log(
    product, *, actor, from_status, to_status, action, reason="", metadata=None
):
    return CatalogModerationLog.objects.create(
        product=product,
        actor=actor,
        from_status=from_status,
        to_status=to_status,
        action=action,
        reason=reason,
        metadata=metadata or {},
    )


def _refresh_search_vector(product):
    """Populate PostgreSQL SearchVector from localized title, brand, category, and specs."""
    title_parts = " ".join(str(v) for v in (product.title or {}).values() if isinstance(v, str))
    desc_parts = " ".join(
        str(v) for v in (product.short_description or {}).values() if isinstance(v, str)
    )
    brand_part = product.brand.get_localized_name() if product.brand else ""
    cat_part = product.category.get_localized_name() if product.category else ""
    spec_parts = " ".join(
        f"{k} {v}" for k, v in (product.specifications or {}).items() if v is not None
    )
    Product.objects.filter(pk=product.pk).update(
        search_vector=SearchVector(
            Value(f"{title_parts} {brand_part} {cat_part} {desc_parts} {spec_parts}"),
            config="english",
        )
    )


def _validate_category_and_brand(category, brand):
    if not category.is_active:
        raise CatalogServiceError(
            "Selected category is inactive.",
            code="category_inactive",
            status_code=400,
            field="category_public_id",
        )
    if not category.allows_products:
        raise CatalogServiceError(
            "Selected category does not allow direct products.",
            code="category_disallows_products",
            status_code=400,
            field="category_public_id",
        )
    if brand is not None and not brand.is_active:
        raise CatalogServiceError(
            "Selected brand is inactive.",
            code="brand_inactive",
            status_code=400,
            field="brand_public_id",
        )


def _check_duplicate_canonical_product(
    *, category, brand, title_map, gtin="", exclude_product_id=None
):
    """Reject or flag duplicates matching approved canonical products by GTIN or identity."""
    approved_qs = Product.objects.filter(
        moderation_status=ModerationStatus.APPROVED,
        merged_into__isnull=True,
    )
    if exclude_product_id:
        approved_qs = approved_qs.exclude(pk=exclude_product_id)

    cleaned_gtin = (gtin or "").strip()
    if cleaned_gtin:
        existing_gtin = approved_qs.filter(gtin=cleaned_gtin).first()
        if existing_gtin is not None:
            raise CatalogServiceError(
                "An approved canonical product with this GTIN already exists.",
                code="duplicate_canonical_product",
                status_code=409,
                details={
                    "existing_product_public_id": [str(existing_gtin.public_id)],
                    "existing_slug": [existing_gtin.slug],
                },
            )

    default_title = resolve_locale_value(title_map, fallback="")
    norm_title = normalize_product_title(default_title)
    if norm_title:
        match_filter = Q(category=category, normalized_title=norm_title)
        if brand is not None:
            match_filter &= Q(brand=brand)
        else:
            match_filter &= Q(brand__isnull=True)
        existing_match = approved_qs.filter(match_filter).first()
        if existing_match is not None:
            raise CatalogServiceError(
                "An approved canonical product with matching category, brand, and title exists.",
                code="duplicate_canonical_product",
                status_code=409,
                details={
                    "existing_product_public_id": [str(existing_match.public_id)],
                    "existing_slug": [existing_match.slug],
                },
            )


def _create_default_variant_if_needed(product, variant_attributes=None):
    attrs = variant_attributes if variant_attributes is not None else {}
    return ProductVariant.objects.create(
        product=product,
        variant_attributes=attrs,
        is_default=True,
        is_active=True,
    )


def create_admin_product(*, actor, data, publish=False, request=None):
    """Create a canonical product as an authorized platform admin."""
    category = data["category"]
    brand = data.get("brand")
    _validate_category_and_brand(category, brand)

    if Product.objects.filter(slug=data["slug"]).exists():
        raise CatalogServiceError(
            f"Product slug '{data['slug']}' already exists.",
            code="product_slug_exists",
            status_code=400,
            field="slug",
        )

    specifications = data.get("specifications", {})
    variant_attrs = data.get("default_variant_attributes")
    validate_category_attribute_values(
        category,
        specifications,
        variant_attributes=variant_attrs,
        check_required_specs=True,
        check_required_variants=publish,
    )

    if publish:
        _check_duplicate_canonical_product(
            category=category,
            brand=brand,
            title_map=data["title"],
            gtin=data.get("gtin", ""),
        )

    target_status = ModerationStatus.APPROVED if publish else ModerationStatus.DRAFT
    now = timezone.now()
    with transaction.atomic():
        product = Product.objects.create(
            category=category,
            brand=brand,
            slug=data["slug"],
            title=data["title"],
            short_description=data.get("short_description", {}),
            description=data.get("description", {}),
            specifications=specifications,
            gtin=data.get("gtin", "").strip(),
            mpn=data.get("mpn", "").strip(),
            moderation_status=target_status,
            is_active=data.get("is_active", True),
            reviewed_by=actor if publish else None,
            reviewed_at=now if publish else None,
            published_at=now if publish else None,
        )
        _create_default_variant_if_needed(product, variant_attributes=variant_attrs or {})
        _refresh_search_vector(product)
        _record_moderation_log(
            product,
            actor=actor,
            from_status="",
            to_status=target_status,
            action="approved" if publish else "created",
        )
        record_audit_log(
            actor=actor,
            action="catalog.product_created",
            target_type="product",
            target_id=product.public_id,
            changes={"slug": product.slug, "moderation_status": target_status},
            request=request,
        )
    return get_admin_product(product.public_id)


def update_admin_product(*, actor, product_uuid, data, request=None):
    """Update canonical product metadata, category, brand, or specifications."""
    with transaction.atomic():
        product = Product.objects.select_for_update().filter(public_id=product_uuid).first()
        if product is None:
            raise CatalogServiceError(
                "Product not found.", code="product_not_found", status_code=404
            )

        category = data.get("category", product.category)
        brand = data["brand"] if "brand" in data else product.brand
        _validate_category_and_brand(category, brand)

        if (
            "slug" in data
            and Product.objects.filter(slug=data["slug"]).exclude(pk=product.pk).exists()
        ):
            raise CatalogServiceError(
                f"Product slug '{data['slug']}' already exists.",
                code="product_slug_exists",
                status_code=400,
                field="slug",
            )

        specs = data.get("specifications", product.specifications)
        validate_category_attribute_values(
            category,
            specs,
            check_required_specs=True,
        )

        updated = []
        for field in (
            "category",
            "brand",
            "slug",
            "title",
            "short_description",
            "description",
            "specifications",
            "gtin",
            "mpn",
            "is_active",
        ):
            if field in data:
                val = data[field]
                if field in {"gtin", "mpn"} and isinstance(val, str):
                    val = val.strip()
                setattr(product, field, val)
                updated.append(field)

        if updated:
            product.save()
            _refresh_search_vector(product)
            record_audit_log(
                actor=actor,
                action="catalog.product_updated",
                target_type="product",
                target_id=product.public_id,
                changes={"updated": updated},
                request=request,
            )
    return get_admin_product(product_uuid)


def create_vendor_product_proposal(*, vendor, actor, data, request=None):
    """Create a DRAFT canonical product proposal on behalf of an approved vendor."""
    category = data["category"]
    brand = data.get("brand")
    _validate_category_and_brand(category, brand)

    if Product.objects.filter(slug=data["slug"]).exists():
        raise CatalogServiceError(
            f"Product slug '{data['slug']}' already exists.",
            code="product_slug_exists",
            status_code=400,
            field="slug",
        )

    specifications = data.get("specifications", {})
    variant_attrs = data.get("default_variant_attributes")
    # Type & non-axis validation immediately; required fields enforced strictly on submit
    validate_category_attribute_values(
        category,
        specifications,
        variant_attributes=variant_attrs,
        check_required_specs=False,
        check_required_variants=False,
    )

    _check_duplicate_canonical_product(
        category=category,
        brand=brand,
        title_map=data["title"],
        gtin=data.get("gtin", ""),
    )

    with transaction.atomic():
        product = Product.objects.create(
            category=category,
            brand=brand,
            proposed_by_vendor=vendor,
            proposed_by_user=actor,
            slug=data["slug"],
            title=data["title"],
            short_description=data.get("short_description", {}),
            description=data.get("description", {}),
            specifications=specifications,
            gtin=data.get("gtin", "").strip(),
            mpn=data.get("mpn", "").strip(),
            moderation_status=ModerationStatus.DRAFT,
            is_active=True,
        )
        _create_default_variant_if_needed(product, variant_attributes=variant_attrs or {})
        _refresh_search_vector(product)
        _record_moderation_log(
            product,
            actor=actor,
            from_status="",
            to_status=ModerationStatus.DRAFT,
            action="proposal_created",
            metadata={"vendor_public_id": str(vendor.public_id)},
        )
        record_audit_log(
            actor=actor,
            action="catalog.proposal_created",
            target_type="product",
            target_id=product.public_id,
            changes={"vendor": vendor.slug, "slug": product.slug},
            request=request,
        )
    return get_vendor_product_proposal(vendor, product.public_id)


def update_vendor_product_proposal(*, vendor, actor, product_uuid, data, request=None):
    """Update a vendor-owned DRAFT or CHANGES_REQUESTED product proposal."""
    with transaction.atomic():
        product = (
            Product.objects.select_for_update()
            .filter(proposed_by_vendor=vendor, public_id=product_uuid)
            .first()
        )
        if product is None:
            raise CatalogServiceError(
                "Product proposal not found.", code="product_not_found", status_code=404
            )
        if product.moderation_status not in VENDOR_EDITABLE_PROPOSAL_STATUSES:
            raise CatalogServiceError(
                f"Proposals in '{product.moderation_status}' status cannot be edited by vendor.",
                code="canonical_product_locked",
                status_code=400,
            )

        category = data.get("category", product.category)
        brand = data["brand"] if "brand" in data else product.brand
        _validate_category_and_brand(category, brand)

        if (
            "slug" in data
            and Product.objects.filter(slug=data["slug"]).exclude(pk=product.pk).exists()
        ):
            raise CatalogServiceError(
                f"Product slug '{data['slug']}' already exists.",
                code="product_slug_exists",
                status_code=400,
                field="slug",
            )

        specs = data.get("specifications", product.specifications)
        validate_category_attribute_values(
            category,
            specs,
            check_required_specs=False,
        )

        updated = []
        for field in (
            "category",
            "brand",
            "slug",
            "title",
            "short_description",
            "description",
            "specifications",
            "gtin",
            "mpn",
        ):
            if field in data:
                val = data[field]
                if field in {"gtin", "mpn"} and isinstance(val, str):
                    val = val.strip()
                setattr(product, field, val)
                updated.append(field)

        if updated:
            product.save()
            _refresh_search_vector(product)
            record_audit_log(
                actor=actor,
                action="catalog.proposal_updated",
                target_type="product",
                target_id=product.public_id,
                changes={"vendor": vendor.slug, "updated": updated},
                request=request,
            )
    return get_vendor_product_proposal(vendor, product_uuid)


def submit_vendor_product_proposal(*, vendor, actor, product_uuid, response_note="", request=None):
    """Validate completeness + duplicates and submit vendor proposal for moderation."""
    with transaction.atomic():
        product = (
            Product.objects.select_for_update(of=("self",))
            .select_related("category", "brand")
            .filter(proposed_by_vendor=vendor, public_id=product_uuid)
            .first()
        )
        if product is None:
            raise CatalogServiceError(
                "Product proposal not found.", code="product_not_found", status_code=404
            )
        if product.moderation_status not in VENDOR_EDITABLE_PROPOSAL_STATUSES:
            raise CatalogServiceError(
                f"Cannot submit proposal from '{product.moderation_status}' status.",
                code="invalid_state_transition",
                status_code=400,
            )

        _validate_category_and_brand(product.category, product.brand)
        validate_category_attribute_values(
            product.category,
            product.specifications,
            check_required_specs=True,
        )

        active_variants = list(product.variants.filter(is_active=True))
        if not active_variants:
            raise CatalogServiceError(
                "At least one active variant is required before submission.",
                code="variant_required",
                status_code=400,
            )
        for variant in active_variants:
            validate_category_attribute_values(
                product.category,
                {},
                variant_attributes=variant.variant_attributes,
                check_required_specs=False,
                check_required_variants=True,
            )

        _check_duplicate_canonical_product(
            category=product.category,
            brand=product.brand,
            title_map=product.title,
            gtin=product.gtin,
            exclude_product_id=product.pk,
        )

        cleaned_response = (response_note or "").strip()
        from_status = product.moderation_status
        product.moderation_status = ModerationStatus.PENDING_REVIEW
        product.save(update_fields=["moderation_status", "updated_at"])
        _record_moderation_log(
            product,
            actor=actor,
            from_status=from_status,
            to_status=ModerationStatus.PENDING_REVIEW,
            action="submitted",
            reason=cleaned_response,
            metadata={"vendor_public_id": str(vendor.public_id)},
        )
        record_audit_log(
            actor=actor,
            action="catalog.proposal_submitted",
            target_type="product",
            target_id=product.public_id,
            changes={"vendor": vendor.slug, "from_status": from_status},
            request=request,
        )
    return get_vendor_product_proposal(vendor, product_uuid)


def _require_editable_product_for_actor(product_uuid, *, vendor=None):
    qs = Product.objects.select_for_update(of=("self",)).select_related("category")
    product = (
        qs.filter(proposed_by_vendor=vendor, public_id=product_uuid).first()
        if vendor is not None
        else qs.filter(public_id=product_uuid).first()
    )
    if product is None:
        raise CatalogServiceError("Product not found.", code="product_not_found", status_code=404)
    if vendor is not None and product.moderation_status not in VENDOR_EDITABLE_PROPOSAL_STATUSES:
        raise CatalogServiceError(
            "Cannot modify variants or media after proposal submission/approval.",
            code="canonical_product_locked",
            status_code=400,
        )
    return product


def add_product_variant(*, actor, product_uuid, data, vendor=None, request=None):
    """Add a canonical ProductVariant validated against category variant-axis attributes."""
    with transaction.atomic():
        product = _require_editable_product_for_actor(product_uuid, vendor=vendor)
        variant_attrs = data.get("variant_attributes", {})
        validate_category_attribute_values(
            product.category,
            {},
            variant_attributes=variant_attrs,
            check_required_specs=False,
            check_required_variants=vendor is None,
        )

        signature = compute_attribute_signature(variant_attrs)
        if ProductVariant.objects.filter(product=product, attribute_signature=signature).exists():
            raise CatalogServiceError(
                "A variant with this exact attribute combination already exists on this product.",
                code="duplicate_variant",
                status_code=409,
                field="variant_attributes",
            )

        wants_default = data.get("is_default", False)
        has_default = ProductVariant.objects.filter(product=product, is_default=True).exists()
        is_default = bool(wants_default or not has_default)
        if is_default and has_default:
            ProductVariant.objects.filter(product=product, is_default=True).update(is_default=False)

        try:
            variant = ProductVariant.objects.create(
                product=product,
                sku_code=data.get("sku_code", ""),
                title_suffix=data.get("title_suffix", {}),
                variant_attributes=variant_attrs,
                gtin=data.get("gtin", "").strip(),
                mpn=data.get("mpn", "").strip(),
                is_default=is_default,
                is_active=data.get("is_active", True),
            )
        except IntegrityError as exc:
            raise CatalogServiceError(
                "Variant conflicts with an existing GTIN or attribute signature.",
                code="variant_conflict",
                status_code=409,
            ) from exc

        record_audit_log(
            actor=actor,
            action="catalog.variant_created",
            target_type="product_variant",
            target_id=variant.public_id,
            changes={"product_slug": product.slug, "is_default": variant.is_default},
            request=request,
        )
    return variant


def update_product_variant(*, actor, product_uuid, variant_uuid, data, vendor=None, request=None):
    """Update a ProductVariant, maintaining default uniqueness and signature uniqueness."""
    with transaction.atomic():
        product = _require_editable_product_for_actor(product_uuid, vendor=vendor)
        variant = (
            ProductVariant.objects.select_for_update()
            .filter(product=product, public_id=variant_uuid)
            .first()
        )
        if variant is None:
            raise CatalogServiceError(
                "Variant not found.", code="variant_not_found", status_code=404
            )

        if "variant_attributes" in data:
            validate_category_attribute_values(
                product.category,
                {},
                variant_attributes=data["variant_attributes"],
                check_required_specs=False,
                check_required_variants=vendor is None,
            )
            sig = compute_attribute_signature(data["variant_attributes"])
            if (
                ProductVariant.objects.filter(product=product, attribute_signature=sig)
                .exclude(pk=variant.pk)
                .exists()
            ):
                raise CatalogServiceError(
                    "Another variant on this product already has those attributes.",
                    code="duplicate_variant",
                    status_code=409,
                    field="variant_attributes",
                )

        if data.get("is_default") is True and not variant.is_default:
            ProductVariant.objects.filter(product=product, is_default=True).exclude(
                pk=variant.pk
            ).update(is_default=False)

        for field in (
            "sku_code",
            "title_suffix",
            "variant_attributes",
            "gtin",
            "mpn",
            "is_default",
            "is_active",
        ):
            if field in data:
                val = data[field]
                if field in {"gtin", "mpn"} and isinstance(val, str):
                    val = val.strip()
                setattr(variant, field, val)
        variant.save()

        record_audit_log(
            actor=actor,
            action="catalog.variant_updated",
            target_type="product_variant",
            target_id=variant.public_id,
            changes={"product_slug": product.slug},
            request=request,
        )
    return variant


def delete_product_variant(*, actor, product_uuid, variant_uuid, vendor=None, request=None):
    """Delete a variant while ensuring products keep at least one variant if approved."""
    with transaction.atomic():
        product = _require_editable_product_for_actor(product_uuid, vendor=vendor)
        variant = (
            ProductVariant.objects.select_for_update()
            .filter(product=product, public_id=variant_uuid)
            .first()
        )
        if variant is None:
            raise CatalogServiceError(
                "Variant not found.", code="variant_not_found", status_code=404
            )

        remaining_count = (
            ProductVariant.objects.filter(product=product).exclude(pk=variant.pk).count()
        )
        if remaining_count == 0:
            raise CatalogServiceError(
                "A product must retain at least one variant.",
                code="last_variant_protected",
                status_code=400,
            )

        was_default = variant.is_default
        target_id = str(variant.public_id)
        variant.delete()

        if was_default:
            replacement = ProductVariant.objects.filter(product=product).order_by("id").first()
            if replacement is not None:
                replacement.is_default = True
                replacement.save(update_fields=["is_default", "updated_at"])

        record_audit_log(
            actor=actor,
            action="catalog.variant_deleted",
            target_type="product_variant",
            target_id=target_id,
            changes={"product_slug": product.slug},
            request=request,
        )


def upload_product_media(*, actor, product_uuid, data, vendor=None, request=None):
    """Validate and upload a public product/variant image preserving single primary image."""
    image_file = data["image"]
    try:
        validate_product_image(image_file)
    except DjangoValidationError as exc:
        raise CatalogServiceError(
            "; ".join(exc.messages),
            code="invalid_product_image",
            status_code=400,
            field="image",
        ) from exc

    with transaction.atomic():
        product = _require_editable_product_for_actor(product_uuid, vendor=vendor)
        variant = data.get("variant")
        if variant is not None and variant.product_id != product.id:
            raise CatalogServiceError(
                "Selected variant does not belong to this product.",
                code="invalid_variant",
                status_code=400,
                field="variant_public_id",
            )

        is_primary = bool(data.get("is_primary", False))
        scope_qs = ProductMedia.objects.filter(
            product=product,
            variant=variant,
            is_active=True,
        )
        if not scope_qs.filter(is_primary=True).exists():
            is_primary = True
        elif is_primary:
            scope_qs.filter(is_primary=True).update(is_primary=False)

        media = ProductMedia.objects.create(
            product=product,
            variant=variant,
            uploaded_by=actor,
            image=image_file,
            alt_text=data.get("alt_text", {}),
            display_order=data.get("display_order", 0),
            is_primary=is_primary,
            is_active=data.get("is_active", True),
        )
        record_audit_log(
            actor=actor,
            action="catalog.media_uploaded",
            target_type="product_media",
            target_id=media.public_id,
            changes={"product_slug": product.slug, "is_primary": media.is_primary},
            request=request,
        )
    return media


def update_product_media(*, actor, product_uuid, media_uuid, data, vendor=None, request=None):
    """Update media ordering, alt_text, active status, or primary designation."""
    with transaction.atomic():
        product = _require_editable_product_for_actor(product_uuid, vendor=vendor)
        media = (
            ProductMedia.objects.select_for_update()
            .filter(product=product, public_id=media_uuid)
            .first()
        )
        if media is None:
            raise CatalogServiceError(
                "Product media not found.", code="media_not_found", status_code=404
            )

        next_active = data.get("is_active", media.is_active)
        next_primary = data.get("is_primary", media.is_primary)
        if next_primary and next_active:
            ProductMedia.objects.filter(
                product=product,
                variant=media.variant,
                is_active=True,
                is_primary=True,
            ).exclude(pk=media.pk).update(is_primary=False)

        for field in ("alt_text", "display_order", "is_primary", "is_active"):
            if field in data:
                setattr(media, field, data[field])
        media.save()
        record_audit_log(
            actor=actor,
            action="catalog.media_updated",
            target_type="product_media",
            target_id=media.public_id,
            changes={"product_slug": product.slug, "is_primary": media.is_primary},
            request=request,
        )
    return media


def delete_product_media(*, actor, product_uuid, media_uuid, vendor=None, request=None):
    """Delete product media and remove stored file cleanly."""
    with transaction.atomic():
        product = _require_editable_product_for_actor(product_uuid, vendor=vendor)
        media = (
            ProductMedia.objects.select_for_update()
            .filter(product=product, public_id=media_uuid)
            .first()
        )
        if media is None:
            raise CatalogServiceError(
                "Product media not found.", code="media_not_found", status_code=404
            )

        target_id = str(media.public_id)
        storage = media.image.storage
        file_name = media.image.name
        media.delete()
        if file_name:
            storage.delete(file_name)
        record_audit_log(
            actor=actor,
            action="catalog.media_deleted",
            target_type="product_media",
            target_id=target_id,
            changes={"product_slug": product.slug},
            request=request,
        )


def moderate_product(
    *,
    admin_user,
    product_uuid,
    action,
    reason="",
    notes="",
    target_product_public_id=None,
    request=None,
):
    """Execute platform-admin moderation transition on a canonical Product or vendor proposal."""
    cleaned_reason = (reason or "").strip()
    cleaned_notes = (notes or "").strip()

    with transaction.atomic():
        product = (
            Product.objects.select_for_update(of=("self",))
            .select_related("category", "brand")
            .filter(public_id=product_uuid)
            .first()
        )
        if product is None:
            raise CatalogServiceError(
                "Product not found.", code="product_not_found", status_code=404
            )

        from_status = product.moderation_status
        now = timezone.now()

        if action == "approve":
            if from_status == ModerationStatus.APPROVED:
                return get_admin_product(product.public_id)
            if from_status not in {
                ModerationStatus.DRAFT,
                ModerationStatus.PENDING_REVIEW,
                ModerationStatus.CHANGES_REQUESTED,
                ModerationStatus.SUSPENDED,
            }:
                raise CatalogServiceError(
                    f"Cannot approve product from '{from_status}' status.",
                    code="invalid_state_transition",
                    status_code=400,
                )

            _validate_category_and_brand(product.category, product.brand)
            validate_category_attribute_values(
                product.category,
                product.specifications,
                check_required_specs=True,
            )
            active_variants = list(product.variants.filter(is_active=True))
            if not active_variants:
                raise CatalogServiceError(
                    "Product must have at least one active variant before approval.",
                    code="variant_required",
                    status_code=400,
                )
            for variant in active_variants:
                validate_category_attribute_values(
                    product.category,
                    {},
                    variant_attributes=variant.variant_attributes,
                    check_required_specs=False,
                    check_required_variants=True,
                )

            _check_duplicate_canonical_product(
                category=product.category,
                brand=product.brand,
                title_map=product.title,
                gtin=product.gtin,
                exclude_product_id=product.pk,
            )

            product.moderation_status = ModerationStatus.APPROVED
            product.reviewed_by = admin_user
            product.reviewed_at = now
            product.published_at = product.published_at or now
            product.rejection_reason = ""
            if cleaned_notes:
                product.moderation_notes = cleaned_notes
            product.save()
            log_action = "approved"
            log_reason = cleaned_notes

        elif action == "request_changes":
            if not cleaned_reason:
                raise CatalogServiceError(
                    "A reason is required when requesting changes.",
                    code="reason_required",
                    status_code=400,
                    field="reason",
                )
            if from_status not in {ModerationStatus.PENDING_REVIEW, ModerationStatus.DRAFT}:
                raise CatalogServiceError(
                    f"Cannot request changes from '{from_status}' status.",
                    code="invalid_state_transition",
                    status_code=400,
                )
            product.moderation_status = ModerationStatus.CHANGES_REQUESTED
            product.reviewed_by = admin_user
            product.reviewed_at = now
            product.rejection_reason = cleaned_reason
            if cleaned_notes:
                product.moderation_notes = cleaned_notes
            product.save()
            log_action = "changes_requested"
            log_reason = cleaned_reason

        elif action == "reject":
            if not cleaned_reason:
                raise CatalogServiceError(
                    "A rejection reason is required.",
                    code="reason_required",
                    status_code=400,
                    field="reason",
                )
            if from_status == ModerationStatus.APPROVED:
                raise CatalogServiceError(
                    "Use 'suspend' rather than 'reject' on already-approved canonical products.",
                    code="invalid_state_transition",
                    status_code=400,
                )
            product.moderation_status = ModerationStatus.REJECTED
            product.is_active = False
            product.reviewed_by = admin_user
            product.reviewed_at = now
            product.rejection_reason = cleaned_reason
            if cleaned_notes:
                product.moderation_notes = cleaned_notes
            product.save()
            log_action = "rejected"
            log_reason = cleaned_reason

        elif action == "suspend":
            if not cleaned_reason:
                raise CatalogServiceError(
                    "A suspension reason is required.",
                    code="reason_required",
                    status_code=400,
                    field="reason",
                )
            if from_status != ModerationStatus.APPROVED:
                raise CatalogServiceError(
                    f"Only approved products can be suspended (current: '{from_status}').",
                    code="invalid_state_transition",
                    status_code=400,
                )
            product.moderation_status = ModerationStatus.SUSPENDED
            product.reviewed_by = admin_user
            product.reviewed_at = now
            product.rejection_reason = cleaned_reason
            if cleaned_notes:
                product.moderation_notes = cleaned_notes
            product.save()
            log_action = "suspended"
            log_reason = cleaned_reason

        elif action == "merge":
            if target_product_public_id is None:
                raise CatalogServiceError(
                    "target_product_public_id is required to merge duplicates.",
                    code="target_product_required",
                    status_code=400,
                    field="target_product_public_id",
                )
            target = (
                Product.objects.filter(
                    public_id=target_product_public_id,
                    moderation_status=ModerationStatus.APPROVED,
                    merged_into__isnull=True,
                )
                .exclude(pk=product.pk)
                .first()
            )
            if target is None:
                raise CatalogServiceError(
                    "Merge target must be an approved non-merged canonical product.",
                    code="invalid_merge_target",
                    status_code=400,
                    field="target_product_public_id",
                )
            product.merged_into = target
            product.moderation_status = ModerationStatus.REJECTED
            product.is_active = False
            product.reviewed_by = admin_user
            product.reviewed_at = now
            product.rejection_reason = (
                cleaned_reason or f"Merged into canonical product {target.public_id}."
            )
            product.save()
            log_action = "merged"
            log_reason = product.rejection_reason

        else:
            raise CatalogServiceError(
                f"Unsupported moderation action '{action}'.",
                code="invalid_moderation_action",
                status_code=400,
                field="action",
            )

        _record_moderation_log(
            product,
            actor=admin_user,
            from_status=from_status,
            to_status=product.moderation_status,
            action=log_action,
            reason=log_reason,
            metadata=(
                {"merged_into_public_id": str(product.merged_into.public_id)}
                if product.merged_into_id
                else {}
            ),
        )
        record_audit_log(
            actor=admin_user,
            action=f"catalog.product_{log_action}",
            target_type="product",
            target_id=product.public_id,
            changes={"from_status": from_status, "to_status": product.moderation_status},
            request=request,
        )
    return get_admin_product(product.public_id)
