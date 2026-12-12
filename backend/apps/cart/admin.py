"""Django Admin registrations for shopping carts and cart items."""

from django.contrib import admin

from .models import Cart, CartItem


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    """Admin configuration for guest and customer carts."""

    list_display = ("public_id", "user", "guest_token", "status", "last_activity_at", "created_at")
    list_filter = ("status",)
    search_fields = ("user__email", "guest_token", "public_id")
    raw_id_fields = ("user", "merged_into")
    readonly_fields = ("public_id", "merged_at", "created_at", "updated_at")


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    """Admin configuration for cart line items."""

    list_display = ("cart", "vendor_offer", "quantity", "unit_price_snapshot", "updated_at")
    search_fields = ("cart__public_id", "vendor_offer__vendor_sku")
    raw_id_fields = ("cart", "vendor_offer")
    readonly_fields = ("public_id", "created_at", "updated_at")
