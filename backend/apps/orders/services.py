"""Authoritative checkout validation, idempotency, inventory reservation, and simulated payment."""

import uuid
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Address
from apps.cart.models import Cart, CartStatus
from apps.cart.selectors import evaluate_cart_summary
from apps.catalog.offer_services import release_reserved_inventory, reserve_inventory_batch
from apps.catalog.services import CatalogServiceError
from common.audit import record_audit_log

from .boundaries import dispatch_phase4_order_creation
from .models import CheckoutStatus, CheckoutSubmission, SimulatedPaymentMethod


class CheckoutServiceError(Exception):
    """Domain error raised by checkout validation and execution."""

    def __init__(self, message, code="checkout_error", status_code=400, field=None, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field
        self.details = details if details is not None else ({field: [message]} if field else {})


def _snapshot_address(address):
    return {
        "public_id": str(address.public_id),
        "label": address.label,
        "recipient_name": address.recipient_name,
        "phone_number": address.phone_number,
        "line1": address.line1,
        "line2": address.line2,
        "landmark": address.landmark,
        "city": address.city,
        "state": address.state,
        "postal_code": address.postal_code,
        "country": address.country,
    }


def _resolve_owned_address(user, shipping_address_uuid):
    if shipping_address_uuid is None:
        raise CheckoutServiceError(
            "A valid shipping address is required for checkout.",
            code="shipping_address_required",
            status_code=400,
            field="shipping_address_public_id",
        )
    address = Address.objects.filter(user=user, public_id=shipping_address_uuid).first()
    if address is None:
        raise CheckoutServiceError(
            "Shipping address not found.",
            code="shipping_address_not_found",
            status_code=404,
            field="shipping_address_public_id",
        )
    return address


def _build_vendor_order_plan(order_reference, cart_summary):
    vendor_orders = []
    for idx, group in enumerate(cart_summary["vendor_groups"], start=1):
        vendor_orders.append(
            {
                "vendor_public_id": group["vendor_public_id"],
                "vendor_slug": group["vendor_slug"],
                "vendor_name": group["vendor_name"],
                "sub_order_reference": f"{order_reference}-V{idx:02d}",
                "subtotal": str(group["subtotal"]),
                "item_count": group["item_count"],
                "items": [
                    {
                        "vendor_offer_public_id": line["vendor_offer_public_id"],
                        "vendor_sku": line["vendor_sku"],
                        "product_slug": line["product_slug"],
                        "product_title": line["product_title"],
                        "variant_attributes": line["variant_attributes"],
                        "unit_price": str(line["unit_price"]),
                        "quantity": int(line["quantity"]),
                        "line_total": str(line["line_total"]),
                    }
                    for line in group["items"]
                ],
            }
        )
    return {
        "parent_order_reference": order_reference,
        "currency": cart_summary["currency"],
        "vendor_orders": vendor_orders,
    }


def validate_checkout(
    *,
    user,
    shipping_address_uuid,
    payment_method=SimulatedPaymentMethod.SIMULATED_CARD,
    language=None,
):
    """Revalidate customer address, cart items, stock, and return authoritative checkout summary."""
    address = _resolve_owned_address(user, shipping_address_uuid)
    cart = Cart.objects.filter(user=user, status=CartStatus.ACTIVE).first()
    cart_summary = evaluate_cart_summary(cart, language=language)

    if cart is None or not cart_summary["vendor_groups"]:
        raise CheckoutServiceError(
            "Shopping cart is empty.",
            code="empty_cart",
            status_code=400,
        )

    if not cart_summary["is_checkout_ready"]:
        raise CheckoutServiceError(
            "One or more items in your cart are unavailable or exceed available stock.",
            code="cart_validation_failed",
            status_code=409,
            details={"warnings": cart_summary["warnings"], "cart": cart_summary},
        )

    subtotal = Decimal(cart_summary["subtotal"])
    shipping_amount = Decimal("0.00")
    tax_amount = Decimal("0.00")
    total_amount = subtotal + shipping_amount + tax_amount

    return {
        "is_valid": True,
        "currency": cart_summary["currency"],
        "payment_method": payment_method,
        "shipping_address": _snapshot_address(address),
        "subtotal_amount": str(subtotal),
        "shipping_amount": str(shipping_amount),
        "tax_amount": str(tax_amount),
        "total_amount": str(total_amount),
        "total_quantity": cart_summary["total_quantity"],
        "vendor_groups": cart_summary["vendor_groups"],
        "warnings": cart_summary["warnings"],
    }


def execute_checkout(
    *,
    user,
    shipping_address_uuid,
    idempotency_key,
    payment_method=SimulatedPaymentMethod.SIMULATED_CARD,
    simulate_outcome="succeed",
    language=None,
    request=None,
):
    """
    Execute idempotent authenticated checkout with pessimistic inventory reservation.

    - Replays prior CheckoutSubmission when `(user, idempotency_key)` matches.
    - Reserves stock deterministically across all vendors via catalog inventory services.
    - Releases reservation cleanly on simulated payment failure leaving Cart active for retry.
    """
    cleaned_key = (idempotency_key or "").strip()
    if not cleaned_key:
        raise CheckoutServiceError(
            "An idempotency key is required for checkout.",
            code="idempotency_key_required",
            status_code=400,
            field="idempotency_key",
        )

    try:
        with transaction.atomic():
            existing = (
                CheckoutSubmission.objects.select_for_update()
                .filter(user=user, idempotency_key=cleaned_key)
                .first()
            )
            if existing is not None:
                return existing, False

            address = _resolve_owned_address(user, shipping_address_uuid)
            cart = (
                Cart.objects.select_for_update()
                .filter(user=user, status=CartStatus.ACTIVE)
                .first()
            )
            if cart is None:
                raise CheckoutServiceError(
                    "Shopping cart is empty.", code="empty_cart", status_code=400
                )

            cart_summary = evaluate_cart_summary(cart, language=language)
            if not cart_summary["vendor_groups"]:
                raise CheckoutServiceError(
                    "Shopping cart is empty.", code="empty_cart", status_code=400
                )
            if not cart_summary["is_checkout_ready"]:
                raise CheckoutServiceError(
                    "Cart validation failed before checkout.",
                    code="cart_validation_failed",
                    status_code=409,
                    details={"warnings": cart_summary["warnings"], "cart": cart_summary},
                )

            subtotal = Decimal(cart_summary["subtotal"])
            shipping_amount = Decimal("0.00")
            tax_amount = Decimal("0.00")
            total_amount = subtotal + shipping_amount + tax_amount

            year = timezone.now().year
            order_ref = f"CB-{year}-{uuid.uuid4().hex[:8].upper()}"
            pay_ref = f"SIM-{uuid.uuid4().hex[:10].upper()}"
            address_snapshot = _snapshot_address(address)
            order_plan = _build_vendor_order_plan(order_ref, cart_summary)

            cart_items = list(
                cart.items.select_related("vendor_offer").order_by("vendor_offer_id")
            )
            reserve_payload = [
                {"vendor_offer_id": item.vendor_offer_id, "quantity": item.quantity}
                for item in cart_items
            ]

            try:
                reserve_inventory_batch(
                    reserve_payload,
                    actor=user,
                    reference_type="checkout_submission",
                    reference_id=order_ref,
                )
            except CatalogServiceError as exc:
                raise CheckoutServiceError(
                    exc.message,
                    code=exc.code,
                    status_code=exc.status_code,
                    details=exc.details,
                ) from exc

            if simulate_outcome == "fail":
                release_reserved_inventory(
                    reserve_payload,
                    actor=user,
                    reference_type="checkout_payment_failed",
                    reference_id=order_ref,
                )
                submission = CheckoutSubmission.objects.create(
                    user=user,
                    cart=cart,
                    idempotency_key=cleaned_key,
                    order_reference=order_ref,
                    status=CheckoutStatus.FAILED,
                    currency=cart_summary["currency"],
                    subtotal_amount=subtotal,
                    shipping_amount=shipping_amount,
                    tax_amount=tax_amount,
                    total_amount=total_amount,
                    shipping_address_snapshot=address_snapshot,
                    vendor_order_plan=order_plan,
                    payment_method=payment_method,
                    payment_status="failed",
                    payment_reference=pay_ref,
                    failure_reason="Simulated payment was declined.",
                )
                record_audit_log(
                    actor=user,
                    action="checkout.payment_failed",
                    target_type="checkout_submission",
                    target_id=submission.public_id,
                    changes={
                        "order_reference": order_ref,
                        "payment_reference": pay_ref,
                        "total_amount": str(total_amount),
                    },
                    request=request,
                )
                return submission, True

            payment_status = "pending" if simulate_outcome == "pending" else "succeeded"
            submission = CheckoutSubmission.objects.create(
                user=user,
                cart=cart,
                idempotency_key=cleaned_key,
                order_reference=order_ref,
                status=CheckoutStatus.COMPLETED,
                currency=cart_summary["currency"],
                subtotal_amount=subtotal,
                shipping_amount=shipping_amount,
                tax_amount=tax_amount,
                total_amount=total_amount,
                shipping_address_snapshot=address_snapshot,
                vendor_order_plan=order_plan,
                payment_method=payment_method,
                payment_status=payment_status,
                payment_reference=pay_ref,
            )

            # Hand off validated multi-vendor blueprint cleanly to Phase 4 boundary
            dispatch_phase4_order_creation(submission)

            cart.status = CartStatus.CONVERTED
            cart.last_activity_at = timezone.now()
            cart.save(update_fields=["status", "last_activity_at", "updated_at"])

            record_audit_log(
                actor=user,
                action="checkout.completed",
                target_type="checkout_submission",
                target_id=submission.public_id,
                changes={
                    "order_reference": order_ref,
                    "vendor_count": len(order_plan["vendor_orders"]),
                    "total_amount": str(total_amount),
                    "payment_status": payment_status,
                },
                request=request,
            )
            return submission, True
    except IntegrityError:
        existing = CheckoutSubmission.objects.filter(
            user=user, idempotency_key=cleaned_key
        ).first()
        if existing is not None:
            return existing, False
        raise
