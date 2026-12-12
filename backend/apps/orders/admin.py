"""Django Admin registrations for CheckoutSubmission, Orders, Payments, Returns, and Refunds."""

from django.contrib import admin

from .models import (
    CheckoutSubmission,
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentAttempt,
    RefundRecord,
    ReturnItem,
    ReturnRequest,
    ReturnStatusHistory,
    VendorOrder,
)


class VendorOrderInline(admin.TabularInline):
    model = VendorOrder
    extra = 0
    readonly_fields = (
        "public_id",
        "sub_order_number",
        "vendor",
        "status",
        "total_amount",
        "refunded_amount",
    )
    can_delete = False


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = (
        "public_id",
        "vendor_sku_snapshot",
        "product_title_snapshot",
        "unit_price",
        "quantity",
        "line_total",
        "refunded_quantity",
    )
    can_delete = False


class ReturnItemInline(admin.TabularInline):
    model = ReturnItem
    extra = 0
    readonly_fields = ("public_id", "order_item", "quantity")
    can_delete = False


@admin.register(CheckoutSubmission)
class CheckoutSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "order_reference",
        "user",
        "status",
        "payment_status",
        "total_amount",
        "created_at",
    )
    list_filter = ("status", "payment_status", "payment_method")
    search_fields = ("order_reference", "user__email", "payment_reference")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "user",
        "status",
        "payment_status",
        "total_amount",
        "refunded_amount",
        "created_at",
    )
    list_filter = ("status", "payment_status", "currency")
    search_fields = ("order_number", "user__email")
    readonly_fields = ("public_id", "created_at", "updated_at")
    inlines = (VendorOrderInline,)


@admin.register(VendorOrder)
class VendorOrderAdmin(admin.ModelAdmin):
    list_display = (
        "sub_order_number",
        "parent_order",
        "vendor",
        "status",
        "total_amount",
        "refunded_amount",
        "inventory_committed",
        "created_at",
    )
    list_filter = ("status", "inventory_committed")
    search_fields = ("sub_order_number", "parent_order__order_number", "vendor__name")
    readonly_fields = ("public_id", "created_at", "updated_at")
    inlines = (OrderItemInline,)


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = (
        "parent_order",
        "vendor_order",
        "target_type",
        "from_status",
        "to_status",
        "actor_role",
        "created_at",
    )
    list_filter = ("target_type", "actor_role", "to_status")
    readonly_fields = (
        "public_id",
        "target_type",
        "parent_order",
        "vendor_order",
        "from_status",
        "to_status",
        "actor",
        "actor_role",
        "reason",
        "metadata",
        "created_at",
        "updated_at",
    )


@admin.register(PaymentAttempt)
class PaymentAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_reference",
        "order",
        "payment_method",
        "amount",
        "status",
        "created_at",
    )
    list_filter = ("status", "payment_method", "adapter")
    search_fields = ("transaction_reference", "order__order_number")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):
    list_display = (
        "return_number",
        "vendor_order",
        "user",
        "status",
        "restock_on_receive",
        "created_at",
    )
    list_filter = ("status", "restock_on_receive")
    search_fields = ("return_number", "vendor_order__sub_order_number", "user__email")
    readonly_fields = ("public_id", "created_at", "updated_at")
    inlines = (ReturnItemInline,)


@admin.register(ReturnStatusHistory)
class ReturnStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("return_request", "from_status", "to_status", "actor", "created_at")
    readonly_fields = (
        "public_id",
        "return_request",
        "from_status",
        "to_status",
        "actor",
        "note",
        "created_at",
        "updated_at",
    )


@admin.register(RefundRecord)
class RefundRecordAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_reference",
        "order",
        "vendor_order",
        "amount",
        "status",
        "processed_at",
        "created_at",
    )
    list_filter = ("status", "adapter")
    search_fields = (
        "transaction_reference",
        "order__order_number",
        "vendor_order__sub_order_number",
    )
    readonly_fields = ("public_id", "created_at", "updated_at")
