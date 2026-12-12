"""Read-only selectors and server-side multi-vendor evaluation for Cart."""

from decimal import Decimal

from django.conf import settings

from apps.catalog.models import ModerationStatus, OfferModerationStatus, OfferStatus
from apps.vendors.models import VendorStatus

from .models import Cart, CartStatus

GUEST_CART_SESSION_KEY = "clickbuy_guest_cart_token"


def get_active_cart_for_request(request):
    """Return existing active Cart for authenticated user or current session guest token."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return (
            Cart.objects.filter(user=user, status=CartStatus.ACTIVE)
            .prefetch_related("items")
            .first()
        )
    guest_token = request.session.get(GUEST_CART_SESSION_KEY)
    if not guest_token:
        return None
    return (
        Cart.objects.filter(guest_token=guest_token, status=CartStatus.ACTIVE)
        .prefetch_related("items")
        .first()
    )


def evaluate_cart_item(item, *, language=None):
    """
    Revalidate a CartItem against live DB VendorOffer, Vendor, Product, and Inventory.

    Never relies on cached totals or client values.
    """
    offer = item.vendor_offer
    variant = offer.product_variant
    product = variant.product
    vendor = offer.vendor
    inventory = getattr(offer, "inventory", None)
    available_qty = inventory.quantity_available if inventory is not None else 0

    issues = []
    if vendor.status != VendorStatus.APPROVED:
        issues.append("vendor_unavailable")
    if (
        offer.moderation_status != OfferModerationStatus.APPROVED
        or offer.status != OfferStatus.ACTIVE
    ):
        issues.append("offer_unavailable")
    if (
        not variant.is_active
        or not product.is_active
        or product.moderation_status != ModerationStatus.APPROVED
        or not product.category.is_active
        or product.merged_into_id is not None
    ):
        issues.append("product_unavailable")

    if not issues:
        if available_qty <= 0:
            issues.append("out_of_stock")
        elif item.quantity > available_qty:
            issues.append("insufficient_stock")
        if item.quantity < offer.min_order_qty:
            issues.append("below_min_order_qty")
        if offer.max_order_qty is not None and item.quantity > offer.max_order_qty:
            issues.append("above_max_order_qty")

    price_changed = item.unit_price_snapshot != offer.price
    live_unit_price = offer.price
    is_available = len(issues) == 0
    line_total = (live_unit_price * item.quantity) if is_available else Decimal("0.00")

    return {
        "item": item,
        "public_id": str(item.public_id),
        "vendor": vendor,
        "offer": offer,
        "variant": variant,
        "product": product,
        "product_title": product.get_localized_title(language),
        "product_slug": product.slug,
        "variant_attributes": variant.variant_attributes,
        "vendor_offer_public_id": str(offer.public_id),
        "vendor_sku": offer.vendor_sku,
        "quantity": item.quantity,
        "unit_price": live_unit_price,
        "previous_unit_price": item.unit_price_snapshot,
        "price_changed": price_changed,
        "currency": offer.currency,
        "line_total": line_total,
        "available_quantity": available_qty,
        "min_order_qty": offer.min_order_qty,
        "max_order_qty": offer.max_order_qty,
        "is_available": is_available,
        "issues": issues,
    }


def evaluate_cart_summary(cart, *, language=None):
    """
    Build authoritative multi-vendor cart summary grouped by vendor in minimal queries.

    Returns a dictionary safe for direct API serialization and checkout validation.
    """
    default_currency = getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR")
    if cart is None:
        return {
            "public_id": None,
            "is_guest": True,
            "currency": default_currency,
            "total_quantity": 0,
            "subtotal": Decimal("0.00"),
            "is_checkout_ready": False,
            "has_issues": False,
            "warnings": [],
            "vendor_groups": [],
        }

    items = list(
        cart.items.select_related(
            "vendor_offer__vendor",
            "vendor_offer__inventory",
            "vendor_offer__product_variant__product__category",
        ).order_by("vendor_offer__vendor__name", "created_at", "id")
    )

    groups_by_vendor = {}
    warnings = []
    subtotal = Decimal("0.00")
    total_qty = 0
    has_blocking_issues = False
    currency = default_currency

    for item in items:
        evaluated = evaluate_cart_item(item, language=language)
        currency = evaluated["currency"]
        vendor = evaluated["vendor"]

        if evaluated["price_changed"]:
            warnings.append(
                {
                    "code": "price_changed",
                    "item_public_id": evaluated["public_id"],
                    "vendor_sku": evaluated["vendor_sku"],
                    "old_price": str(evaluated["previous_unit_price"]),
                    "new_price": str(evaluated["unit_price"]),
                }
            )
        if not evaluated["is_available"]:
            has_blocking_issues = True
            warnings.append(
                {
                    "code": "item_invalid",
                    "item_public_id": evaluated["public_id"],
                    "vendor_sku": evaluated["vendor_sku"],
                    "issues": evaluated["issues"],
                }
            )

        if evaluated["is_available"]:
            subtotal += evaluated["line_total"]
            total_qty += evaluated["quantity"]

        v_key = str(vendor.public_id)
        if v_key not in groups_by_vendor:
            groups_by_vendor[v_key] = {
                "vendor_public_id": v_key,
                "vendor_name": vendor.name,
                "vendor_slug": vendor.slug,
                "subtotal": Decimal("0.00"),
                "item_count": 0,
                "items": [],
            }

        group = groups_by_vendor[v_key]
        if evaluated["is_available"]:
            group["subtotal"] += evaluated["line_total"]
            group["item_count"] += evaluated["quantity"]

        group["items"].append(
            {
                "public_id": evaluated["public_id"],
                "vendor_offer_public_id": evaluated["vendor_offer_public_id"],
                "vendor_sku": evaluated["vendor_sku"],
                "product_slug": evaluated["product_slug"],
                "product_title": evaluated["product_title"],
                "variant_attributes": evaluated["variant_attributes"],
                "quantity": evaluated["quantity"],
                "unit_price": str(evaluated["unit_price"]),
                "previous_unit_price": str(evaluated["previous_unit_price"]),
                "price_changed": evaluated["price_changed"],
                "currency": evaluated["currency"],
                "line_total": str(evaluated["line_total"]),
                "available_quantity": evaluated["available_quantity"],
                "min_order_qty": evaluated["min_order_qty"],
                "max_order_qty": evaluated["max_order_qty"],
                "is_available": evaluated["is_available"],
                "issues": evaluated["issues"],
            }
        )

    vendor_groups = []
    for group in groups_by_vendor.values():
        group["subtotal"] = str(group["subtotal"])
        vendor_groups.append(group)

    return {
        "public_id": str(cart.public_id),
        "is_guest": cart.user_id is None,
        "currency": currency,
        "total_quantity": total_qty,
        "subtotal": str(subtotal),
        "is_checkout_ready": (len(items) > 0 and not has_blocking_issues),
        "has_issues": has_blocking_issues,
        "warnings": warnings,
        "vendor_groups": vendor_groups,
    }
