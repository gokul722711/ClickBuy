"""Order & vendor sub-order status state machines and parent-order status synchronization."""

from .models import OrderStatusHistory, ParentOrderStatus, VendorOrderStatus


class OrderServiceError(Exception):
    """Domain error raised across Phase 4 order, payment, cancellation, return & refund services."""

    def __init__(self, message, code="order_error", status_code=400, field=None, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field
        self.details = details if details is not None else ({field: [message]} if field else {})


# Explicit allowed vendor sub-order transitions. Backward transitions are strictly prohibited.
VENDOR_ALLOWED_TRANSITIONS = {
    VendorOrderStatus.PENDING_CONFIRMATION: {
        VendorOrderStatus.CONFIRMED,
        VendorOrderStatus.CANCELLED,
    },
    VendorOrderStatus.CONFIRMED: {
        VendorOrderStatus.PROCESSING,
        VendorOrderStatus.PACKED,
        VendorOrderStatus.SHIPPED,
        VendorOrderStatus.CANCELLED,
    },
    VendorOrderStatus.PROCESSING: {
        VendorOrderStatus.PACKED,
        VendorOrderStatus.SHIPPED,
        VendorOrderStatus.CANCELLED,
    },
    VendorOrderStatus.PACKED: {
        VendorOrderStatus.SHIPPED,
        VendorOrderStatus.CANCELLED,
    },
    VendorOrderStatus.SHIPPED: {
        VendorOrderStatus.DELIVERED,
    },
    VendorOrderStatus.DELIVERED: {
        VendorOrderStatus.RETURN_REQUESTED,
        VendorOrderStatus.REFUNDED,
    },
    VendorOrderStatus.CANCELLED: {
        VendorOrderStatus.REFUNDED,
    },
    VendorOrderStatus.RETURN_REQUESTED: {
        VendorOrderStatus.DELIVERED,
        VendorOrderStatus.RETURNED,
        VendorOrderStatus.REFUNDED,
    },
    VendorOrderStatus.RETURNED: {
        VendorOrderStatus.RETURN_REQUESTED,
        VendorOrderStatus.REFUNDED,
    },
    VendorOrderStatus.REFUNDED: set(),
}

PRE_DISPATCH_CANCELLABLE_STATUSES = {
    VendorOrderStatus.PENDING_CONFIRMATION,
    VendorOrderStatus.CONFIRMED,
    VendorOrderStatus.PROCESSING,
    VendorOrderStatus.PACKED,
}

VENDOR_FULFILLMENT_TRANSITION_CHOICES = {
    VendorOrderStatus.PROCESSING,
    VendorOrderStatus.PACKED,
}


def validate_vendor_transition(current_status, target_status):
    """Raise OrderServiceError unless the sub-order transition is allowed."""
    if current_status == target_status:
        raise OrderServiceError(
            f"Sub-order is already in '{current_status}' status.",
            code="duplicate_status_transition",
            status_code=409,
        )
    allowed = VENDOR_ALLOWED_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise OrderServiceError(
            f"Cannot transition sub-order from '{current_status}' to '{target_status}'.",
            code="invalid_status_transition",
            status_code=409,
        )


def compute_parent_order_status(vendor_statuses):
    """Derive deterministic parent Order status from all constituent VendorOrder statuses."""
    if not vendor_statuses:
        return ParentOrderStatus.PENDING_CONFIRMATION

    if all(s == VendorOrderStatus.CANCELLED for s in vendor_statuses):
        return ParentOrderStatus.CANCELLED

    closed_terminal = {VendorOrderStatus.CANCELLED, VendorOrderStatus.REFUNDED}
    remaining = [s for s in vendor_statuses if s not in closed_terminal]
    if not remaining:
        return ParentOrderStatus.REFUNDED

    if any(s == VendorOrderStatus.RETURN_REQUESTED for s in remaining):
        return ParentOrderStatus.RETURN_REQUESTED
    if any(s == VendorOrderStatus.RETURNED for s in remaining):
        return ParentOrderStatus.RETURNED
    if any(s == VendorOrderStatus.DELIVERED for s in remaining):
        if all(s == VendorOrderStatus.DELIVERED for s in remaining):
            return ParentOrderStatus.DELIVERED
        return ParentOrderStatus.PARTIALLY_DELIVERED
    if any(s == VendorOrderStatus.SHIPPED for s in remaining):
        if all(s == VendorOrderStatus.SHIPPED for s in remaining):
            return ParentOrderStatus.SHIPPED
        return ParentOrderStatus.PARTIALLY_SHIPPED
    if any(s in {VendorOrderStatus.PROCESSING, VendorOrderStatus.PACKED} for s in remaining):
        return ParentOrderStatus.PROCESSING
    if any(s == VendorOrderStatus.CONFIRMED for s in remaining):
        return ParentOrderStatus.CONFIRMED
    return ParentOrderStatus.PENDING_CONFIRMATION


def sync_parent_order_status(order, *, actor=None, actor_role="system", reason="", metadata=None):
    """Recompute and persist parent Order status from locked child VendorOrders."""
    statuses = list(order.vendor_orders.order_by("id").values_list("status", flat=True))
    next_status = compute_parent_order_status(statuses)
    if next_status == order.status:
        return order

    old_status = order.status
    order.status = next_status
    order.save(update_fields=["status", "updated_at"])
    OrderStatusHistory.objects.create(
        target_type="parent_order",
        parent_order=order,
        from_status=old_status,
        to_status=next_status,
        actor=actor,
        actor_role=actor_role,
        reason=reason or "Synchronized from vendor sub-order lifecycle",
        metadata=metadata or {},
    )
    return order
