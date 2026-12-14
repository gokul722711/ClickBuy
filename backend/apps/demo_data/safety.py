"""Environment guards, DB identity verification, dry-run isolation, and entity digests."""

import contextlib
import copy
import hashlib
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.files.storage import storages
from django.db import connection, transaction
from django.test.utils import override_settings

from .manifest import compute_canonical_sha256

SAFE_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", ""}


class DemoDataSafetyError(Exception):
    """Raised when an operation violates demo environment, DB identity, or dry-run boundaries."""


def ensure_non_production_environment():
    """Block demo provisioning or cleanup when configured with production settings."""
    settings_module = os.environ.get("DJANGO_SETTINGS_MODULE", "").strip()
    if settings_module == "config.settings.prod" or settings_module.endswith(".prod"):
        raise DemoDataSafetyError(
            "Demo data commands are prohibited when DJANGO_SETTINGS_MODULE points to production."
        )


def verify_demo_database_identity():
    """
    Verify active PostgreSQL database is an intended local/demo or test database.

    Returns an audit dictionary identifying environment, DB engine, name, host, and MEDIA_ROOT.
    """
    ensure_non_production_environment()

    db_cfg = settings.DATABASES.get("default", {})
    engine = db_cfg.get("ENGINE", "")
    db_name = str(db_cfg.get("NAME", ""))
    db_host = str(db_cfg.get("HOST", ""))

    if "postgresql" not in engine:
        raise DemoDataSafetyError(f"Unsupported DB engine '{engine}'; PostgreSQL is required.")

    is_allowed_name = db_name == "clickbuy" or db_name.startswith("test_clickbuy")
    if not is_allowed_name or db_host not in SAFE_LOCAL_HOSTS:
        raise DemoDataSafetyError(
            f"Refusing demo import against unverified database target name='{db_name}', "
            f"host='{db_host}'."
        )

    with connection.cursor() as cur:
        cur.execute("SELECT current_database(), current_user")
        pg_database, pg_user = cur.fetchone()

    if pg_database != db_name:
        raise DemoDataSafetyError(
            f"Active PostgreSQL current_database() '{pg_database}' != configured NAME '{db_name}'."
        )

    return {
        "settings_module": os.environ.get("DJANGO_SETTINGS_MODULE", ""),
        "debug": bool(settings.DEBUG),
        "engine": engine,
        "database_name": pg_database,
        "database_user": pg_user,
        "database_host": db_host,
        "media_root": str(settings.MEDIA_ROOT),
    }


def compute_category_digest(category_data):
    """Canonical SHA-256 digest of a Category definition or live model instance."""
    if hasattr(category_data, "slug"):
        payload = {
            "slug": category_data.slug,
            "parent_slug": category_data.parent.slug if category_data.parent_id else None,
            "name": category_data.name,
            "description": category_data.description,
            "allows_products": bool(category_data.allows_products),
            "is_active": bool(category_data.is_active),
            "display_order": int(category_data.display_order),
        }
    else:
        payload = {
            "slug": category_data["slug"],
            "parent_slug": category_data.get("parent_slug"),
            "name": category_data["name"],
            "description": category_data.get("description", {}),
            "allows_products": bool(category_data.get("allows_products", True)),
            "is_active": bool(category_data.get("is_active", True)),
            "display_order": int(category_data.get("display_order", 0)),
        }
    return compute_canonical_sha256(payload)


def compute_brand_digest(brand_data):
    """Canonical SHA-256 digest of a Brand definition or live model instance."""
    if hasattr(brand_data, "slug"):
        payload = {
            "slug": brand_data.slug,
            "name": brand_data.name,
            "description": brand_data.description,
            "is_active": bool(brand_data.is_active),
        }
    else:
        payload = {
            "slug": brand_data["slug"],
            "name": brand_data["name"],
            "description": brand_data.get("description", {}),
            "is_active": bool(brand_data.get("is_active", True)),
        }
    return compute_canonical_sha256(payload)


def compute_attribute_digest(attr_data):
    """Canonical SHA-256 digest of a CategoryAttribute definition or live model instance."""
    if hasattr(attr_data, "code"):
        payload = {
            "category_slug": attr_data.category.slug,
            "code": attr_data.code,
            "labels": attr_data.labels,
            "data_type": attr_data.data_type,
            "unit": attr_data.unit,
            "validation_rules": attr_data.validation_rules,
            "is_required": bool(attr_data.is_required),
            "is_searchable": bool(attr_data.is_searchable),
            "is_filterable": bool(attr_data.is_filterable),
            "is_displayable": bool(attr_data.is_displayable),
            "is_variant_axis": bool(attr_data.is_variant_axis),
            "inherit_to_children": bool(attr_data.inherit_to_children),
            "display_order": int(attr_data.display_order),
            "is_active": bool(attr_data.is_active),
        }
    else:
        payload = {
            "category_slug": attr_data["category_slug"],
            "code": attr_data["code"],
            "labels": attr_data["labels"],
            "data_type": attr_data["data_type"],
            "unit": attr_data.get("unit", ""),
            "validation_rules": attr_data.get("validation_rules", {}),
            "is_required": bool(attr_data.get("is_required", False)),
            "is_searchable": bool(attr_data.get("is_searchable", False)),
            "is_filterable": bool(attr_data.get("is_filterable", False)),
            "is_displayable": bool(attr_data.get("is_displayable", True)),
            "is_variant_axis": bool(attr_data.get("is_variant_axis", False)),
            "inherit_to_children": bool(attr_data.get("inherit_to_children", True)),
            "display_order": int(attr_data.get("display_order", 0)),
            "is_active": bool(attr_data.get("is_active", True)),
        }
    return compute_canonical_sha256(payload)


def compute_option_digest(option_data, *, attribute_code=None, category_slug=None):
    """Canonical SHA-256 digest of an AttributeOption definition or live model instance."""
    if hasattr(option_data, "value"):
        payload = {
            "category_slug": option_data.attribute.category.slug,
            "attribute_code": option_data.attribute.code,
            "value": option_data.value,
            "labels": option_data.labels,
            "metadata": option_data.metadata,
            "display_order": int(option_data.display_order),
            "is_active": bool(option_data.is_active),
        }
    else:
        payload = {
            "category_slug": category_slug,
            "attribute_code": attribute_code,
            "value": option_data["value"],
            "labels": option_data["labels"],
            "metadata": option_data.get("metadata", {}),
            "display_order": int(option_data.get("display_order", 0)),
            "is_active": bool(option_data.get("is_active", True)),
        }
    return compute_canonical_sha256(payload)


def compute_product_digest(product):
    """Canonical SHA-256 digest of a live or dict canonical Product."""
    if hasattr(product, "slug"):
        payload = {
            "slug": product.slug,
            "category_slug": product.category.slug,
            "brand_slug": product.brand.slug if product.brand_id else None,
            "title": product.title,
            "short_description": product.short_description,
            "description": product.description,
            "specifications": product.specifications,
            "gtin": product.gtin,
            "mpn": product.mpn,
            "moderation_status": product.moderation_status,
            "is_active": bool(product.is_active),
        }
    else:
        payload = {
            "slug": product["slug"],
            "category_slug": product["category_slug"],
            "brand_slug": product.get("brand_slug"),
            "title": product["title"],
            "short_description": product.get("short_description", {}),
            "description": product.get("description", {}),
            "specifications": product.get("specifications", {}),
            "gtin": product.get("gtin", ""),
            "mpn": product.get("mpn", ""),
            "moderation_status": product["lifecycle_target"],
            "is_active": bool(product.get("is_active", True)),
        }
    return compute_canonical_sha256(payload)


def compute_variant_digest(variant):
    """Canonical SHA-256 digest of a live or dict ProductVariant."""
    if hasattr(variant, "attribute_signature"):
        payload = {
            "product_slug": variant.product.slug,
            "sku_code": variant.sku_code,
            "title_suffix": variant.title_suffix,
            "variant_attributes": variant.variant_attributes,
            "attribute_signature": variant.attribute_signature,
            "gtin": variant.gtin,
            "mpn": variant.mpn,
            "is_default": bool(variant.is_default),
            "is_active": bool(variant.is_active),
        }
    else:
        payload = {
            "product_slug": variant["product_slug"],
            "sku_code": variant.get("sku_code", ""),
            "title_suffix": variant.get("title_suffix", {}),
            "variant_attributes": variant.get("variant_attributes", {}),
            "attribute_signature": variant["attribute_signature"],
            "gtin": variant.get("gtin", ""),
            "mpn": variant.get("mpn", ""),
            "is_default": bool(variant.get("is_default", False)),
            "is_active": bool(variant.get("is_active", True)),
        }
    return compute_canonical_sha256(payload)


def compute_media_digest(media):
    """Canonical SHA-256 digest of a live ProductMedia row including image byte hash."""
    image_sha = ""
    if getattr(media, "image", None) and media.image.name:
        try:
            with media.image.open("rb") as fh:
                image_sha = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            image_sha = media.image.name
    payload = {
        "product_slug": media.product.slug,
        "variant_signature": media.variant.attribute_signature if media.variant_id else None,
        "image_sha256": image_sha,
        "alt_text": media.alt_text,
        "display_order": int(media.display_order),
        "is_primary": bool(media.is_primary),
        "is_active": bool(media.is_active),
    }
    return compute_canonical_sha256(payload)


def compute_user_digest(user):
    """Canonical SHA-256 digest of a live accounts.User record."""
    return compute_canonical_sha256(
        {
            "email": user.email,
            "full_name": user.full_name,
            "is_active": bool(user.is_active),
            "is_email_verified": bool(user.is_email_verified),
            "is_staff": bool(user.is_staff),
            "is_superuser": bool(user.is_superuser),
        }
    )


def compute_vendor_digest(vendor):
    """Canonical SHA-256 digest of a live vendors.Vendor organization."""
    return compute_canonical_sha256(
        {
            "name": vendor.name,
            "slug": vendor.slug,
            "status": vendor.status,
            "legal_name": vendor.legal_name,
            "business_email": vendor.business_email,
            "business_phone": vendor.business_phone,
            "country": vendor.country,
            "state": vendor.state,
            "city": vendor.city,
            "address_line": vendor.address_line,
            "postal_code": vendor.postal_code,
            "description": vendor.description,
        }
    )


def compute_vendor_application_digest(application):
    """Canonical SHA-256 digest of a live vendors.VendorApplication."""
    return compute_canonical_sha256(
        {
            "applicant_email": application.applicant.email,
            "status": application.status,
            "legal_name": application.legal_name,
            "store_name": application.store_name,
            "desired_slug": application.desired_slug,
            "business_type": application.business_type,
            "registration_number": application.registration_number,
            "business_email": application.business_email,
            "business_phone": application.business_phone,
            "approved_vendor_slug": (
                application.approved_vendor.slug if application.approved_vendor_id else None
            ),
        }
    )


def compute_vendor_membership_digest(membership):
    """Canonical SHA-256 digest of a live vendors.VendorMembership."""
    return compute_canonical_sha256(
        {
            "user_email": membership.user.email,
            "vendor_slug": membership.vendor.slug,
            "role_code": membership.role.code,
            "status": membership.status,
            "is_default": bool(membership.is_default),
        }
    )


def compute_vendor_shipping_profile_digest(profile):
    """Canonical SHA-256 digest of a live shipping.VendorShippingProfile."""
    return compute_canonical_sha256(
        {
            "vendor_slug": profile.vendor.slug,
            "default_carrier_name": profile.default_carrier_name,
            "handling_time_days": int(profile.handling_time_days),
            "estimated_delivery_min_days": int(profile.estimated_delivery_min_days),
            "estimated_delivery_max_days": int(profile.estimated_delivery_max_days),
            "shipping_origin_city": profile.shipping_origin_city,
            "shipping_origin_state": profile.shipping_origin_state,
            "shipping_origin_postal_code": profile.shipping_origin_postal_code,
            "shipping_origin_country": profile.shipping_origin_country,
            "is_active": bool(profile.is_active),
        }
    )


def compute_vendor_offer_digest(offer):
    """Canonical SHA-256 digest of a live catalog.VendorOffer."""
    return compute_canonical_sha256(
        {
            "vendor_slug": offer.vendor.slug,
            "variant_public_id": str(offer.product_variant.public_id),
            "vendor_sku": offer.vendor_sku,
            "price": f"{offer.price:.2f}",
            "compare_at_price": (
                f"{offer.compare_at_price:.2f}" if offer.compare_at_price is not None else None
            ),
            "currency": offer.currency,
            "handling_time_days": int(offer.handling_time_days),
            "min_order_qty": int(offer.min_order_qty),
            "max_order_qty": (
                int(offer.max_order_qty) if offer.max_order_qty is not None else None
            ),
            "status": offer.status,
            "moderation_status": offer.moderation_status,
        }
    )


def compute_inventory_digest(inventory):
    """Canonical SHA-256 digest of a live catalog.Inventory row."""
    return compute_canonical_sha256(
        {
            "vendor_sku": inventory.vendor_offer.vendor_sku,
            "vendor_slug": inventory.vendor.slug,
            "quantity_on_hand": int(inventory.quantity_on_hand),
            "quantity_reserved": int(inventory.quantity_reserved),
            "low_stock_threshold": int(inventory.low_stock_threshold),
        }
    )


@contextlib.contextmanager
def demo_dry_run_context(*, dry_run):
    """
    Isolate database, media files, emails, and Celery tasks when dry_run=True.

    Even when dry_run=False, suppresses external SMTP via locmem EmailBackend and
    Celery async dispatch during CLI demo seeding/importing.
    """
    if not dry_run:
        with (
            override_settings(
                EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                CELERY_TASK_ALWAYS_EAGER=False,
            ),
            patch("celery.app.task.Task.apply_async", return_value=None),
            patch("celery.app.task.Task.delay", return_value=None),
            patch(
                "apps.catalog.offer_services.notify_vendor_members_by_permission", return_value=[]
            ),
            patch("common.notifications.notify_vendor_members_by_permission", return_value=[]),
            patch("common.notifications.notify_user", return_value=None),
        ):
            yield
        return

    with tempfile.TemporaryDirectory(prefix="clickbuy_demo_dryrun_") as tmp_root:
        tmp_path = Path(tmp_root)
        tmp_media = tmp_path / "media"
        tmp_private = tmp_path / "private_media"
        tmp_media.mkdir(parents=True, exist_ok=True)
        tmp_private.mkdir(parents=True, exist_ok=True)

        storages_cfg = copy.deepcopy(getattr(settings, "STORAGES", {}))
        storages_cfg.setdefault("default", {})
        storages_cfg["default"]["BACKEND"] = "django.core.files.storage.FileSystemStorage"
        storages_cfg["default"]["OPTIONS"] = {"location": str(tmp_media)}
        storages_cfg.setdefault("private", {})
        storages_cfg["private"]["BACKEND"] = "django.core.files.storage.FileSystemStorage"
        storages_cfg["private"]["OPTIONS"] = {"location": str(tmp_private), "base_url": None}

        original_storages = dict(getattr(storages, "_storages", {}))
        storages._storages.clear()

        def _noop_on_commit(func, *args, **kwargs):
            return None

        try:
            with (
                override_settings(
                    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                    CELERY_TASK_ALWAYS_EAGER=False,
                    MEDIA_ROOT=tmp_media,
                    PRIVATE_MEDIA_ROOT=tmp_private,
                    STORAGES=storages_cfg,
                ),
                patch("celery.app.task.Task.apply_async", return_value=None),
                patch("celery.app.task.Task.delay", return_value=None),
                patch(
                    "apps.catalog.offer_services.notify_vendor_members_by_permission",
                    return_value=[],
                ),
                patch("common.notifications.notify_vendor_members_by_permission", return_value=[]),
                patch("common.notifications.notify_user", return_value=None),
                patch.object(connection, "on_commit", side_effect=_noop_on_commit),
            ):
                with transaction.atomic():
                    try:
                        yield
                    finally:
                        transaction.set_rollback(True)
        finally:
            storages._storages.clear()
            storages._storages.update(original_storages)
