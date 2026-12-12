"""Business services for guest/customer multi-vendor carts, validation, and idempotent merge."""

import uuid

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import ModerationStatus, OfferModerationStatus, OfferStatus, VendorOffer
from apps.vendors.models import VendorStatus
from common.audit import record_audit_log

from .models import Cart, CartItem, CartStatus
from .selectors import GUEST_CART_SESSION_KEY, evaluate_cart_summary


class CartServiceError(Exception):
    """Domain error raised by shopping cart operations."""

    def __init__(self, message, code="cart_error", status_code=400, field=None, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field
        self.details = details if details is not None else ({field: [message]} if field else {})


def _validate_offer_for_cart(offer, target_qty):
    """Verify live offer/vendor/product status, order bounds, and stock availability."""
    variant = offer.product_variant
    product = variant.product
    if offer.vendor.status != VendorStatus.APPROVED:
        raise CartServiceError(
            "This vendor is currently unavailable.",
            code="vendor_unavailable",
            status_code=400,
        )
    if (
        offer.moderation_status != OfferModerationStatus.APPROVED
        or offer.status != OfferStatus.ACTIVE
    ):
        raise CartServiceError(
            "This vendor offer is not currently active.",
            code="offer_unavailable",
            status_code=400,
        )
    if (
        not variant.is_active
        or not product.is_active
        or product.moderation_status != ModerationStatus.APPROVED
        or not product.category.is_active
        or product.merged_into_id is not None
    ):
        raise CartServiceError(
            "This product is no longer available for purchase.",
            code="product_unavailable",
            status_code=400,
        )
    if target_qty < offer.min_order_qty:
        raise CartServiceError(
            f"Minimum order quantity for '{offer.vendor_sku}' is {offer.min_order_qty}.",
            code="below_min_order_qty",
            status_code=400,
            field="quantity",
        )
    if offer.max_order_qty is not None and target_qty > offer.max_order_qty:
        raise CartServiceError(
            f"Maximum order quantity for '{offer.vendor_sku}' is {offer.max_order_qty}.",
            code="above_max_order_qty",
            status_code=400,
            field="quantity",
        )
    inventory = getattr(offer, "inventory", None)
    available = inventory.quantity_available if inventory is not None else 0
    if available < target_qty:
        raise CartServiceError(
            (
                f"Insufficient available stock for '{offer.vendor_sku}': "
                f"requested {target_qty}, available {available}."
            ),
            code="insufficient_stock",
            status_code=409,
            field="quantity",
        )


def _get_or_create_locked_cart(request):
    """Get or create and lock the active Cart for current user or server guest session."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        cart, _ = Cart.objects.select_for_update().get_or_create(
            user=user,
            status=CartStatus.ACTIVE,
            defaults={"last_activity_at": timezone.now()},
        )
        return cart

    guest_token = request.session.get(GUEST_CART_SESSION_KEY)
    if not guest_token:
        guest_token = uuid.uuid4().hex
        request.session[GUEST_CART_SESSION_KEY] = guest_token
        request.session.modified = True

    cart, _ = Cart.objects.select_for_update().get_or_create(
        guest_token=guest_token,
        status=CartStatus.ACTIVE,
        defaults={"last_activity_at": timezone.now()},
    )
    return cart


def _find_locked_owned_cart(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return (
            Cart.objects.select_for_update()
            .filter(user=user, status=CartStatus.ACTIVE)
            .first()
        )
    guest_token = request.session.get(GUEST_CART_SESSION_KEY)
    if not guest_token:
        return None
    return (
        Cart.objects.select_for_update()
        .filter(guest_token=guest_token, status=CartStatus.ACTIVE)
        .first()
    )


def add_item_to_cart(*, request, vendor_offer_uuid, quantity, language=None):
    """Add or increment a VendorOffer line inside the guest or authenticated cart."""
    qty = int(quantity)
    if qty < 1:
        raise CartServiceError(
            "Quantity must be at least 1.",
            code="invalid_quantity",
            status_code=400,
            field="quantity",
        )

    with transaction.atomic():
        offer = (
            VendorOffer.objects.select_related(
                "vendor", "inventory", "product_variant__product__category"
            )
            .filter(public_id=vendor_offer_uuid)
            .first()
        )
        if offer is None:
            raise CartServiceError(
                "Vendor offer not found.", code="offer_not_found", status_code=404
            )

        cart = _get_or_create_locked_cart(request)
        existing_item = (
            CartItem.objects.select_for_update()
            .filter(cart=cart, vendor_offer=offer)
            .first()
        )
        target_qty = qty + (existing_item.quantity if existing_item else 0)
        _validate_offer_for_cart(offer, target_qty)

        if existing_item is not None:
            existing_item.quantity = target_qty
            existing_item.unit_price_snapshot = offer.price
            existing_item.save(update_fields=["quantity", "unit_price_snapshot", "updated_at"])
        else:
            CartItem.objects.create(
                cart=cart,
                vendor_offer=offer,
                quantity=target_qty,
                unit_price_snapshot=offer.price,
            )

        cart.last_activity_at = timezone.now()
        cart.save(update_fields=["last_activity_at", "updated_at"])

    return evaluate_cart_summary(cart, language=language)


def update_cart_item(*, request, item_uuid, quantity, language=None):
    """Set exact quantity for an owner-scoped CartItem after live stock/offer validation."""
    qty = int(quantity)
    if qty < 1:
        raise CartServiceError(
            "Quantity must be at least 1.",
            code="invalid_quantity",
            status_code=400,
            field="quantity",
        )

    with transaction.atomic():
        cart = _find_locked_owned_cart(request)
        if cart is None:
            raise CartServiceError("Cart item not found.", code="item_not_found", status_code=404)

        item = (
            CartItem.objects.select_for_update(of=("self",))
            .select_related(
                "vendor_offer__vendor",
                "vendor_offer__inventory",
                "vendor_offer__product_variant__product__category",
            )
            .filter(cart=cart, public_id=item_uuid)
            .first()
        )
        if item is None:
            raise CartServiceError("Cart item not found.", code="item_not_found", status_code=404)

        _validate_offer_for_cart(item.vendor_offer, qty)
        item.quantity = qty
        item.unit_price_snapshot = item.vendor_offer.price
        item.save(update_fields=["quantity", "unit_price_snapshot", "updated_at"])

        cart.last_activity_at = timezone.now()
        cart.save(update_fields=["last_activity_at", "updated_at"])

    return evaluate_cart_summary(cart, language=language)


def remove_cart_item(*, request, item_uuid, language=None):
    """Remove a line item strictly belonging to the requesting guest session or customer."""
    with transaction.atomic():
        cart = _find_locked_owned_cart(request)
        if cart is None:
            raise CartServiceError("Cart item not found.", code="item_not_found", status_code=404)

        item = CartItem.objects.filter(cart=cart, public_id=item_uuid).first()
        if item is None:
            raise CartServiceError("Cart item not found.", code="item_not_found", status_code=404)

        item.delete()
        cart.last_activity_at = timezone.now()
        cart.save(update_fields=["last_activity_at", "updated_at"])

    return evaluate_cart_summary(cart, language=language)


def validate_cart_and_sync_prices(*, request, sync_prices=True, language=None):
    """Revalidate all cart lines against live catalog/inventory and return validation summary."""
    with transaction.atomic():
        cart = _find_locked_owned_cart(request)
        summary = evaluate_cart_summary(cart, language=language)
        if sync_prices and cart is not None:
            items = list(cart.items.select_related("vendor_offer").all())
            for item in items:
                if item.unit_price_snapshot != item.vendor_offer.price:
                    item.unit_price_snapshot = item.vendor_offer.price
                    item.save(update_fields=["unit_price_snapshot", "updated_at"])
        return summary


def merge_guest_cart_into_user_cart(*, request, user, guest_token=None, language=None):
    """
    Safely and idempotently merge any active guest session cart into `user`'s Cart.

    - Handles duplicate offer lines, unavailable/suspended offers, stock caps & price updates.
    - Marks guest cart `MERGED` and clears session token so replay cannot duplicate quantities.
    """
    if request is None or user is None or not user.is_active:
        return {"merged": False, "adjusted_items": [], "skipped_items": [], "warnings": []}

    resolved_token = guest_token or request.session.get(GUEST_CART_SESSION_KEY)
    if not resolved_token:
        return {"merged": False, "adjusted_items": [], "skipped_items": [], "warnings": []}

    adjusted_items = []
    skipped_items = []
    warnings = []

    with transaction.atomic():
        guest_cart = (
            Cart.objects.select_for_update()
            .filter(guest_token=resolved_token, status=CartStatus.ACTIVE)
            .first()
        )
        if guest_cart is None:
            request.session.pop(GUEST_CART_SESSION_KEY, None)
            request.session.modified = True
            return {"merged": False, "adjusted_items": [], "skipped_items": [], "warnings": []}

        customer_cart, _ = Cart.objects.select_for_update().get_or_create(
            user=user,
            status=CartStatus.ACTIVE,
            defaults={"last_activity_at": timezone.now()},
        )

        guest_items = list(
            CartItem.objects.select_for_update(of=("self",))
            .select_related(
                "vendor_offer__vendor",
                "vendor_offer__inventory",
                "vendor_offer__product_variant__product__category",
            )
            .filter(cart=guest_cart)
            .order_by("vendor_offer_id", "id")
        )

        existing_by_offer = {
            ci.vendor_offer_id: ci
            for ci in CartItem.objects.select_for_update().filter(cart=customer_cart)
        }

        for g_item in guest_items:
            offer = g_item.vendor_offer
            variant = offer.product_variant
            product = variant.product
            inventory = getattr(offer, "inventory", None)
            available_qty = inventory.quantity_available if inventory is not None else 0

            eligible = (
                offer.vendor.status == VendorStatus.APPROVED
                and offer.moderation_status == OfferModerationStatus.APPROVED
                and offer.status == OfferStatus.ACTIVE
                and variant.is_active
                and product.is_active
                and product.moderation_status == ModerationStatus.APPROVED
                and product.category.is_active
                and product.merged_into_id is None
            )
            if not eligible or available_qty < offer.min_order_qty:
                skipped_items.append(
                    {
                        "vendor_sku": offer.vendor_sku,
                        "reason": "offer_unavailable" if not eligible else "insufficient_stock",
                    }
                )
                continue

            existing = existing_by_offer.get(offer.id)
            desired_qty = g_item.quantity + (existing.quantity if existing is not None else 0)
            max_allowed = available_qty
            if offer.max_order_qty is not None:
                max_allowed = min(max_allowed, offer.max_order_qty)

            final_qty = min(desired_qty, max_allowed)
            if final_qty < offer.min_order_qty:
                skipped_items.append(
                    {"vendor_sku": offer.vendor_sku, "reason": "below_min_order_qty"}
                )
                continue

            if final_qty < desired_qty:
                adjusted_items.append(
                    {
                        "vendor_sku": offer.vendor_sku,
                        "requested_quantity": desired_qty,
                        "merged_quantity": final_qty,
                        "reason": "capped_to_stock_or_limit",
                    }
                )
            if g_item.unit_price_snapshot != offer.price:
                warnings.append(
                    {
                        "code": "price_changed",
                        "vendor_sku": offer.vendor_sku,
                        "old_price": str(g_item.unit_price_snapshot),
                        "new_price": str(offer.price),
                    }
                )

            if existing is not None:
                existing.quantity = final_qty
                existing.unit_price_snapshot = offer.price
                existing.save(update_fields=["quantity", "unit_price_snapshot", "updated_at"])
            else:
                new_item = CartItem.objects.create(
                    cart=customer_cart,
                    vendor_offer=offer,
                    quantity=final_qty,
                    unit_price_snapshot=offer.price,
                )
                existing_by_offer[offer.id] = new_item

        guest_cart.status = CartStatus.MERGED
        guest_cart.merged_into = customer_cart
        guest_cart.merged_at = timezone.now()
        guest_cart.save(update_fields=["status", "merged_into", "merged_at", "updated_at"])

        customer_cart.last_activity_at = timezone.now()
        customer_cart.save(update_fields=["last_activity_at", "updated_at"])

        record_audit_log(
            actor=user,
            action="cart.guest_merged",
            target_type="cart",
            target_id=customer_cart.public_id,
            changes={
                "guest_cart_public_id": str(guest_cart.public_id),
                "adjusted_count": len(adjusted_items),
                "skipped_count": len(skipped_items),
            },
            request=request,
        )

    request.session.pop(GUEST_CART_SESSION_KEY, None)
    request.session.modified = True

    cart_summary = evaluate_cart_summary(customer_cart, language=language)
    return {
        "merged": True,
        "adjusted_items": adjusted_items,
        "skipped_items": skipped_items,
        "warnings": warnings,
        "cart": cart_summary,
    }
