"""DRF serializers for Phase 4 Orders, Sub-Orders, Payments, Returns, and Refunds."""

from decimal import Decimal

from rest_framework import serializers

from apps.shipping.serializers import ShipmentSerializer

from .models import (
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentAttempt,
    RefundRecord,
    ReturnItem,
    ReturnRequest,
    ReturnStatusHistory,
    SimulatedPaymentMethod,
    VendorOrder,
)


class OrderItemSerializer(serializers.ModelSerializer):
    """Immutable historical line item snapshot."""

    class Meta:
        model = OrderItem
        fields = (
            "public_id",
            "vendor_sku_snapshot",
            "product_slug_snapshot",
            "product_title_snapshot",
            "variant_attributes_snapshot",
            "unit_price",
            "quantity",
            "line_total",
            "refunded_quantity",
        )
        read_only_fields = fields


class OrderStatusHistorySerializer(serializers.ModelSerializer):
    """Append-only order & sub-order status audit event."""

    vendor_order_public_id = serializers.UUIDField(
        source="vendor_order.public_id", read_only=True, default=None
    )

    class Meta:
        model = OrderStatusHistory
        fields = (
            "public_id",
            "target_type",
            "vendor_order_public_id",
            "from_status",
            "to_status",
            "actor_role",
            "reason",
            "metadata",
            "created_at",
        )
        read_only_fields = fields


class PaymentAttemptSerializer(serializers.ModelSerializer):
    """Simulated payment attempt representation."""

    class Meta:
        model = PaymentAttempt
        fields = (
            "public_id",
            "adapter",
            "payment_method",
            "amount",
            "currency",
            "status",
            "transaction_reference",
            "failure_reason",
            "created_at",
        )
        read_only_fields = fields


class RefundRecordSerializer(serializers.ModelSerializer):
    """Simulated refund record representation."""

    order_public_id = serializers.UUIDField(source="order.public_id", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    vendor_order_public_id = serializers.UUIDField(source="vendor_order.public_id", read_only=True)
    sub_order_number = serializers.CharField(source="vendor_order.sub_order_number", read_only=True)
    return_public_id = serializers.UUIDField(
        source="return_request.public_id", read_only=True, default=None
    )

    class Meta:
        model = RefundRecord
        fields = (
            "public_id",
            "order_public_id",
            "order_number",
            "vendor_order_public_id",
            "sub_order_number",
            "return_public_id",
            "amount",
            "currency",
            "status",
            "adapter",
            "transaction_reference",
            "reason",
            "failure_reason",
            "processed_at",
            "created_at",
        )
        read_only_fields = fields


class VendorOrderSerializer(serializers.ModelSerializer):
    """Vendor sub-order with line items and shipments."""

    parent_order_public_id = serializers.UUIDField(source="parent_order.public_id", read_only=True)
    parent_order_number = serializers.CharField(source="parent_order.order_number", read_only=True)
    payment_status = serializers.CharField(source="parent_order.payment_status", read_only=True)
    vendor_public_id = serializers.UUIDField(source="vendor.public_id", read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)
    shipments = ShipmentSerializer(many=True, read_only=True)

    class Meta:
        model = VendorOrder
        fields = (
            "public_id",
            "parent_order_public_id",
            "parent_order_number",
            "payment_status",
            "sub_order_number",
            "vendor_public_id",
            "vendor_name_snapshot",
            "vendor_slug_snapshot",
            "status",
            "subtotal_amount",
            "shipping_amount",
            "tax_amount",
            "total_amount",
            "refunded_amount",
            "inventory_committed",
            "confirmed_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "cancellation_reason",
            "items",
            "shipments",
            "created_at",
        )
        read_only_fields = fields


class VendorOrderDetailSerializer(VendorOrderSerializer):
    """Detailed vendor sub-order including shipping address and audit timeline."""

    shipping_address_snapshot = serializers.JSONField(
        source="parent_order.shipping_address_snapshot", read_only=True
    )
    status_history = OrderStatusHistorySerializer(many=True, read_only=True)
    refunds = RefundRecordSerializer(many=True, read_only=True)

    class Meta(VendorOrderSerializer.Meta):
        fields = VendorOrderSerializer.Meta.fields + (
            "shipping_address_snapshot",
            "status_history",
            "refunds",
        )


class OrderListSerializer(serializers.ModelSerializer):
    """Customer/Admin parent order summary including nested sub-orders."""

    vendor_orders = VendorOrderSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            "public_id",
            "order_number",
            "status",
            "payment_status",
            "currency",
            "subtotal_amount",
            "shipping_amount",
            "tax_amount",
            "total_amount",
            "refunded_amount",
            "shipping_address_snapshot",
            "cancelled_at",
            "cancellation_reason",
            "vendor_orders",
            "created_at",
        )
        read_only_fields = fields


class OrderDetailSerializer(OrderListSerializer):
    """Full parent order detail including payment attempts, timeline, and refunds."""

    status_history = OrderStatusHistorySerializer(many=True, read_only=True)
    payment_attempts = PaymentAttemptSerializer(many=True, read_only=True)
    refunds = RefundRecordSerializer(many=True, read_only=True)

    class Meta(OrderListSerializer.Meta):
        fields = OrderListSerializer.Meta.fields + (
            "status_history",
            "payment_attempts",
            "refunds",
        )


class AdminOrderDetailSerializer(OrderDetailSerializer):
    """Platform-admin parent order detail exposing customer identity context."""

    customer_public_id = serializers.UUIDField(source="user.public_id", read_only=True)
    customer_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta(OrderDetailSerializer.Meta):
        fields = OrderDetailSerializer.Meta.fields + ("customer_public_id", "customer_email")


class ReturnItemSerializer(serializers.ModelSerializer):
    """Returned line item snapshot."""

    order_item_public_id = serializers.UUIDField(source="order_item.public_id", read_only=True)
    vendor_sku_snapshot = serializers.CharField(
        source="order_item.vendor_sku_snapshot", read_only=True
    )
    product_title_snapshot = serializers.CharField(
        source="order_item.product_title_snapshot", read_only=True
    )
    unit_price = serializers.DecimalField(
        source="order_item.unit_price", max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = ReturnItem
        fields = (
            "public_id",
            "order_item_public_id",
            "vendor_sku_snapshot",
            "product_title_snapshot",
            "unit_price",
            "quantity",
        )
        read_only_fields = fields


class ReturnStatusHistorySerializer(serializers.ModelSerializer):
    """Immutable return status timeline entry."""

    class Meta:
        model = ReturnStatusHistory
        fields = ("public_id", "from_status", "to_status", "note", "created_at")
        read_only_fields = fields


class ReturnRequestSerializer(serializers.ModelSerializer):
    """Full ReturnRequest payload with items, history, and associated refunds."""

    vendor_order_public_id = serializers.UUIDField(source="vendor_order.public_id", read_only=True)
    sub_order_number = serializers.CharField(source="vendor_order.sub_order_number", read_only=True)
    vendor_public_id = serializers.UUIDField(source="vendor_order.vendor.public_id", read_only=True)
    items = ReturnItemSerializer(many=True, read_only=True)
    status_history = ReturnStatusHistorySerializer(many=True, read_only=True)
    refunds = RefundRecordSerializer(many=True, read_only=True)

    class Meta:
        model = ReturnRequest
        fields = (
            "public_id",
            "return_number",
            "vendor_order_public_id",
            "sub_order_number",
            "vendor_public_id",
            "status",
            "reason",
            "description",
            "decision_note",
            "decided_at",
            "received_at",
            "restock_on_receive",
            "items",
            "status_history",
            "refunds",
            "created_at",
        )
        read_only_fields = fields


class CancelReasonSerializer(serializers.Serializer):
    """Input validation for customer, vendor, and admin cancellations."""

    reason = serializers.CharField(max_length=500)


class PaymentRetrySerializer(serializers.Serializer):
    """Input validation for idempotent simulated payment retries."""

    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True)
    payment_method = serializers.ChoiceField(
        choices=SimulatedPaymentMethod.choices,
        required=False,
        allow_null=True,
        default=None,
    )
    simulate_outcome = serializers.ChoiceField(
        choices=("succeed", "pending", "fail"),
        required=False,
        default="succeed",
    )


class VendorOrderTransitionSerializer(serializers.Serializer):
    """Input validation for vendor processing/packed transitions."""

    status = serializers.ChoiceField(choices=(("processing", "Processing"), ("packed", "Packed")))
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ReturnItemInputSerializer(serializers.Serializer):
    """Line item selection for customer return creation."""

    order_item_public_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class ReturnRequestCreateSerializer(serializers.Serializer):
    """Input validation for customer partial/full return requests."""

    items = ReturnItemInputSerializer(many=True, allow_empty=False)
    reason = serializers.CharField(max_length=160)
    description = serializers.CharField(required=False, allow_blank=True, default="")


class ReturnDecisionSerializer(serializers.Serializer):
    """Input validation for vendor/admin return approval or rejection."""

    decision = serializers.ChoiceField(choices=(("approve", "Approve"), ("reject", "Reject")))
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    restock_on_receive = serializers.BooleanField(required=False, default=True)


class ReturnReceiveSerializer(serializers.Serializer):
    """Input validation for recording physical receipt and optional restock."""

    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    restock = serializers.BooleanField(required=False, allow_null=True, default=None)


class AdminRefundCreateSerializer(serializers.Serializer):
    """Input validation for platform-admin idempotent simulated refunds."""

    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True)
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    return_public_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    simulate_outcome = serializers.ChoiceField(
        choices=("succeed", "fail"),
        required=False,
        default="succeed",
    )
