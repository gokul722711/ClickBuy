"""Phase 3 checkout and Phase 4 Order, VendorOrder, PaymentAttempt, Return & Refund models."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from common.models import PublicUUIDModel, TimeStampedModel


class CheckoutStatus(models.TextChoices):
    """Lifecycle states of an idempotent Phase 3 checkout transaction."""

    INITIATED = "initiated", "Initiated"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class SimulatedPaymentMethod(models.TextChoices):
    """Supported simulated payment flows (no raw card details ever stored)."""

    SIMULATED_CARD = "simulated_card", "Simulated Card"
    SIMULATED_UPI = "simulated_upi", "Simulated UPI"
    SIMULATED_NETBANKING = "simulated_netbanking", "Simulated NetBanking"


class ParentOrderStatus(models.TextChoices):
    """Aggregate lifecycle states for a customer's parent Order."""

    PENDING_CONFIRMATION = "pending_confirmation", "Pending Confirmation"
    CONFIRMED = "confirmed", "Confirmed"
    PROCESSING = "processing", "Processing"
    PARTIALLY_SHIPPED = "partially_shipped", "Partially Shipped"
    SHIPPED = "shipped", "Shipped"
    PARTIALLY_DELIVERED = "partially_delivered", "Partially Delivered"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"
    RETURN_REQUESTED = "return_requested", "Return Requested"
    RETURNED = "returned", "Returned"
    REFUNDED = "refunded", "Refunded"


class VendorOrderStatus(models.TextChoices):
    """Independent vendor fulfillment lifecycle states for a VendorOrder sub-order."""

    PENDING_CONFIRMATION = "pending_confirmation", "Pending Confirmation"
    CONFIRMED = "confirmed", "Confirmed"
    PROCESSING = "processing", "Processing"
    PACKED = "packed", "Packed"
    SHIPPED = "shipped", "Shipped"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"
    RETURN_REQUESTED = "return_requested", "Return Requested"
    RETURNED = "returned", "Returned"
    REFUNDED = "refunded", "Refunded"


class PaymentAttemptStatus(models.TextChoices):
    """Simulated payment attempt states (zero raw card details stored)."""

    INITIATED = "initiated", "Initiated"
    PENDING = "pending", "Pending"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"


class ReturnStatus(models.TextChoices):
    """Lifecycle states of a customer ReturnRequest."""

    REQUESTED = "requested", "Requested"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    RECEIVED = "received", "Received"
    REFUNDED = "refunded", "Refunded"


class RefundStatus(models.TextChoices):
    """Lifecycle states of a simulated RefundRecord."""

    PENDING = "pending", "Pending"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


class CheckoutSubmission(PublicUUIDModel, TimeStampedModel):
    """Idempotent checkout transaction boundary preparing Phase 4 Parent/Vendor Orders."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="checkout_submissions",
    )
    cart = models.ForeignKey(
        "cart.Cart",
        on_delete=models.PROTECT,
        related_name="checkout_submissions",
    )
    idempotency_key = models.CharField(max_length=128)
    order_reference = models.CharField(max_length=40, unique=True)
    status = models.CharField(
        max_length=20,
        choices=CheckoutStatus.choices,
        default=CheckoutStatus.INITIATED,
        db_index=True,
    )
    currency = models.CharField(max_length=8, default="INR")
    subtotal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_address_snapshot = models.JSONField(default=dict)
    vendor_order_plan = models.JSONField(default=dict)
    payment_method = models.CharField(
        max_length=40,
        choices=SimulatedPaymentMethod.choices,
        default=SimulatedPaymentMethod.SIMULATED_CARD,
    )
    payment_status = models.CharField(max_length=24, default="pending")
    payment_reference = models.CharField(max_length=64, blank=True, default="")
    failure_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "orders_checkout_submission"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "idempotency_key"],
                name="uq_orders_chk_user_idem",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "created_at"], name="ix_orders_chk_user_ts"),
        ]

    def __str__(self):
        return f"Checkout({self.order_reference} [{self.status}])"


class Order(PublicUUIDModel, TimeStampedModel):
    """Customer's persistent parent order aggregating one or more VendorOrder sub-orders."""

    checkout_submission = models.OneToOneField(
        CheckoutSubmission,
        on_delete=models.PROTECT,
        related_name="order",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    order_number = models.CharField(max_length=40, unique=True)
    status = models.CharField(
        max_length=32,
        choices=ParentOrderStatus.choices,
        default=ParentOrderStatus.PENDING_CONFIRMATION,
        db_index=True,
    )
    payment_status = models.CharField(max_length=24, default="pending", db_index=True)
    currency = models.CharField(max_length=8, default="INR")
    subtotal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    refunded_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    shipping_address_snapshot = models.JSONField(default=dict)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_parent_orders",
    )

    class Meta:
        db_table = "orders_order"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(total_amount__gte=0),
                name="ck_orders_ord_total_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(refunded_amount__gte=0) & Q(refunded_amount__lte=F("total_amount")),
                name="ck_orders_ord_ref_bounds",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status", "created_at"], name="ix_orders_ord_user_st_ts"),
        ]

    def __str__(self):
        return f"Order({self.order_number} [{self.status}])"


class VendorOrder(PublicUUIDModel, TimeStampedModel):
    """Vendor-specific sub-order scoped strictly to a single Vendor organization."""

    parent_order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="vendor_orders",
    )
    vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.PROTECT,
        related_name="vendor_orders",
    )
    sub_order_number = models.CharField(max_length=48, unique=True)
    vendor_name_snapshot = models.CharField(max_length=200)
    vendor_slug_snapshot = models.SlugField(max_length=200)
    status = models.CharField(
        max_length=32,
        choices=VendorOrderStatus.choices,
        default=VendorOrderStatus.PENDING_CONFIRMATION,
        db_index=True,
    )
    subtotal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    refunded_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    inventory_committed = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_vendor_orders",
    )

    class Meta:
        db_table = "orders_vendor_order"
        ordering = ["sub_order_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["parent_order", "vendor"],
                name="uq_orders_vo_parent_vendor",
            ),
            models.CheckConstraint(
                condition=Q(total_amount__gte=0),
                name="ck_orders_vo_total_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(refunded_amount__gte=0) & Q(refunded_amount__lte=F("total_amount")),
                name="ck_orders_vo_ref_bounds",
            ),
        ]
        indexes = [
            models.Index(fields=["vendor", "status", "created_at"], name="ix_orders_vo_vend_st_ts"),
        ]

    def __str__(self):
        return f"VendorOrder({self.sub_order_number} [{self.status}])"


class OrderItem(PublicUUIDModel, TimeStampedModel):
    """Immutable historical snapshot of a purchased VendorOffer line item."""

    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    vendor_offer = models.ForeignKey(
        "catalog.VendorOffer",
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    vendor_sku_snapshot = models.CharField(max_length=120)
    product_slug_snapshot = models.SlugField(max_length=200)
    product_title_snapshot = models.CharField(max_length=255)
    variant_attributes_snapshot = models.JSONField(default=dict, blank=True)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    refunded_quantity = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "orders_order_item"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gte=1), name="ck_orders_item_qty_gte_1"),
            models.CheckConstraint(condition=Q(unit_price__gt=0), name="ck_orders_item_px_gt_0"),
            models.CheckConstraint(
                condition=Q(refunded_quantity__lte=F("quantity")),
                name="ck_orders_item_ref_lte_qty",
            ),
        ]

    def __str__(self):
        return f"OrderItem({self.vendor_sku_snapshot} x{self.quantity})"


class OrderStatusHistory(PublicUUIDModel, TimeStampedModel):
    """Append-only audit log of parent order and vendor sub-order status transitions."""

    target_type = models.CharField(max_length=24, db_index=True)
    parent_order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=32, blank=True, default="")
    to_status = models.CharField(max_length=32)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_status_actions",
    )
    actor_role = models.CharField(max_length=24, default="system")
    reason = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "orders_status_history"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["parent_order", "created_at"], name="ix_orders_hist_par_ts"),
            models.Index(fields=["vendor_order", "created_at"], name="ix_orders_hist_vo_ts"),
        ]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("OrderStatusHistory entries are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.target_type}: {self.from_status} -> {self.to_status}"


class PaymentAttempt(PublicUUIDModel, TimeStampedModel):
    """Simulated payment attempt record (never stores real card numbers or CVV)."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="payment_attempts",
    )
    adapter = models.CharField(max_length=40, default="simulated")
    payment_method = models.CharField(
        max_length=40,
        choices=SimulatedPaymentMethod.choices,
        default=SimulatedPaymentMethod.SIMULATED_CARD,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=8, default="INR")
    status = models.CharField(
        max_length=24,
        choices=PaymentAttemptStatus.choices,
        default=PaymentAttemptStatus.INITIATED,
        db_index=True,
    )
    transaction_reference = models.CharField(max_length=64, unique=True)
    idempotency_key = models.CharField(max_length=128)
    external_reference = models.CharField(max_length=120, null=True, blank=True)
    failure_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "orders_payment_attempt"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "idempotency_key"],
                name="uq_orders_pay_order_idem",
            ),
            models.UniqueConstraint(
                fields=["external_reference"],
                condition=Q(external_reference__isnull=False) & Q(external_reference__gt=""),
                name="uq_orders_pay_ext_ref",
            ),
        ]

    def __str__(self):
        return f"PaymentAttempt({self.transaction_reference} [{self.status}])"


class ReturnRequest(PublicUUIDModel, TimeStampedModel):
    """Customer return request scoped to a delivered VendorOrder."""

    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.CASCADE,
        related_name="return_requests",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="return_requests",
    )
    return_number = models.CharField(max_length=48, unique=True)
    status = models.CharField(
        max_length=24,
        choices=ReturnStatus.choices,
        default=ReturnStatus.REQUESTED,
        db_index=True,
    )
    reason = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    decision_note = models.TextField(blank=True, default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_returns",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    restock_on_receive = models.BooleanField(default=True)

    class Meta:
        db_table = "orders_return_request"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["vendor_order", "status"], name="ix_orders_ret_vo_status"),
            models.Index(fields=["user", "status"], name="ix_orders_ret_user_status"),
        ]

    def __str__(self):
        return f"Return({self.return_number} [{self.status}])"


class ReturnItem(PublicUUIDModel, TimeStampedModel):
    """Specific OrderItem and quantity included in a ReturnRequest (supports partial returns)."""

    return_request = models.ForeignKey(
        ReturnRequest,
        on_delete=models.CASCADE,
        related_name="items",
    )
    order_item = models.ForeignKey(
        OrderItem,
        on_delete=models.PROTECT,
        related_name="return_items",
    )
    quantity = models.PositiveIntegerField()

    class Meta:
        db_table = "orders_return_item"
        constraints = [
            models.UniqueConstraint(
                fields=["return_request", "order_item"],
                name="uq_orders_ret_item",
            ),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="ck_orders_ret_qty_gte_1"),
        ]

    def __str__(self):
        return f"ReturnItem({self.order_item.vendor_sku_snapshot} x{self.quantity})"


class ReturnStatusHistory(PublicUUIDModel, TimeStampedModel):
    """Append-only return lifecycle history."""

    return_request = models.ForeignKey(
        ReturnRequest,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=24, blank=True, default="")
    to_status = models.CharField(max_length=24)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_status_actions",
    )
    note = models.TextField(blank=True, default="")

    class Meta:
        db_table = "orders_return_status_history"
        ordering = ["created_at", "id"]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("ReturnStatusHistory entries are immutable.")
        return super().save(*args, **kwargs)


class RefundRecord(PublicUUIDModel, TimeStampedModel):
    """Simulated refund record supporting idempotent full and partial refunds."""

    order = models.ForeignKey(
        Order,
        on_delete=models.PROTECT,
        related_name="refunds",
    )
    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.PROTECT,
        related_name="refunds",
    )
    return_request = models.ForeignKey(
        ReturnRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="refunds",
    )
    idempotency_key = models.CharField(max_length=128)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=8, default="INR")
    status = models.CharField(
        max_length=24,
        choices=RefundStatus.choices,
        default=RefundStatus.PENDING,
        db_index=True,
    )
    adapter = models.CharField(max_length=40, default="simulated")
    transaction_reference = models.CharField(max_length=64, unique=True)
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="initiated_refunds",
    )
    reason = models.TextField(blank=True, default="")
    failure_reason = models.TextField(blank=True, default="")
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "orders_refund_record"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "idempotency_key"],
                name="uq_orders_refund_order_idem",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="ck_orders_refund_amt_gt_0"),
        ]

    def __str__(self):
        return (
            f"Refund({self.transaction_reference}: {self.amount} {self.currency} [{self.status}])"
        )
