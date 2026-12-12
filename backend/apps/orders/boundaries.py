"""Typed integration boundary contract for Phase 4 Parent Order and Vendor Sub-Order creation."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class OrderLineContract:
    """Authoritative order line snapshot produced at Phase 3 checkout."""

    vendor_offer_public_id: str
    vendor_sku: str
    product_slug: str
    product_title: str
    variant_attributes: dict
    unit_price: str
    quantity: int
    line_total: str


@dataclass(frozen=True)
class VendorSubOrderContract:
    """Authoritative per-vendor sub-order blueprint produced at Phase 3 checkout."""

    vendor_public_id: str
    vendor_slug: str
    vendor_name: str
    sub_order_reference: str
    subtotal: str
    items: list[OrderLineContract] = field(default_factory=list)


@dataclass(frozen=True)
class ParentOrderContract:
    """Authoritative multi-vendor parent order contract handed off to Phase 4."""

    checkout_public_id: str
    order_reference: str
    customer_public_id: str
    currency: str
    subtotal_amount: str
    shipping_amount: str
    tax_amount: str
    total_amount: str
    shipping_address_snapshot: dict
    payment_method: str
    payment_status: str
    payment_reference: str
    vendor_orders: list[VendorSubOrderContract] = field(default_factory=list)


def build_parent_order_contract(submission):
    """Build deterministic Phase 4 ParentOrderContract from a completed CheckoutSubmission."""
    plan = submission.vendor_order_plan or {}
    vendor_contracts = []
    for v_entry in plan.get("vendor_orders", []):
        lines = [
            OrderLineContract(
                vendor_offer_public_id=item["vendor_offer_public_id"],
                vendor_sku=item["vendor_sku"],
                product_slug=item["product_slug"],
                product_title=item["product_title"],
                variant_attributes=item["variant_attributes"],
                unit_price=str(item["unit_price"]),
                quantity=int(item["quantity"]),
                line_total=str(item["line_total"]),
            )
            for item in v_entry.get("items", [])
        ]
        vendor_contracts.append(
            VendorSubOrderContract(
                vendor_public_id=v_entry["vendor_public_id"],
                vendor_slug=v_entry["vendor_slug"],
                vendor_name=v_entry["vendor_name"],
                sub_order_reference=v_entry["sub_order_reference"],
                subtotal=str(v_entry["subtotal"]),
                items=lines,
            )
        )
    return ParentOrderContract(
        checkout_public_id=str(submission.public_id),
        order_reference=submission.order_reference,
        customer_public_id=str(submission.user.public_id),
        currency=submission.currency,
        subtotal_amount=str(submission.subtotal_amount),
        shipping_amount=str(submission.shipping_amount),
        tax_amount=str(submission.tax_amount),
        total_amount=str(submission.total_amount),
        shipping_address_snapshot=submission.shipping_address_snapshot,
        payment_method=submission.payment_method,
        payment_status=submission.payment_status,
        payment_reference=submission.payment_reference,
        vendor_orders=vendor_contracts,
    )


def dispatch_phase4_order_creation(submission):
    """
    Phase 3 -> Phase 4 integration seam invoked inside the atomic checkout transaction.

    Persists `Order`, `VendorOrder`, `OrderItem`, `OrderStatusHistory`, and `PaymentAttempt`
    idempotently using the validated ParentOrderContract.
    """
    from .order_services import convert_checkout_to_orders

    order, _created = convert_checkout_to_orders(submission, actor=submission.user)
    return order
