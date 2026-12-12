"""Django Admin registrations for Phase 3 CheckoutSubmission records."""

from django.contrib import admin

from .models import CheckoutSubmission


@admin.register(CheckoutSubmission)
class CheckoutSubmissionAdmin(admin.ModelAdmin):
    """Read-oriented admin view for idempotent checkout submissions."""

    list_display = (
        "order_reference",
        "user",
        "status",
        "payment_status",
        "total_amount",
        "currency",
        "created_at",
    )
    list_filter = ("status", "payment_status", "payment_method", "currency")
    search_fields = ("order_reference", "idempotency_key", "payment_reference", "user__email")
    raw_id_fields = ("user", "cart")
    readonly_fields = (
        "public_id",
        "user",
        "cart",
        "idempotency_key",
        "order_reference",
        "status",
        "currency",
        "subtotal_amount",
        "shipping_amount",
        "tax_amount",
        "total_amount",
        "shipping_address_snapshot",
        "vendor_order_plan",
        "payment_method",
        "payment_status",
        "payment_reference",
        "failure_reason",
        "created_at",
        "updated_at",
    )
