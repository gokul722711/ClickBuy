"""Guest session and authenticated multi-vendor shopping cart models."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from common.models import PublicUUIDModel, TimeStampedModel


class CartStatus(models.TextChoices):
    """Lifecycle states of a guest or customer shopping cart."""

    ACTIVE = "active", "Active"
    MERGED = "merged", "Merged"
    CONVERTED = "converted", "Converted"


class Cart(PublicUUIDModel, TimeStampedModel):
    """Unified multi-vendor shopping cart bound either to a User or a server guest token."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="carts",
    )
    guest_token = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=CartStatus.choices,
        default=CartStatus.ACTIVE,
        db_index=True,
    )
    merged_into = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="merged_sources",
    )
    merged_at = models.DateTimeField(null=True, blank=True)
    last_activity_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "cart_cart"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(user__isnull=False) & Q(guest_token__isnull=True))
                    | (Q(user__isnull=True) & Q(guest_token__isnull=False))
                ),
                name="ck_cart_owner_xor",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status=CartStatus.ACTIVE),
                name="uq_cart_active_user",
            ),
            models.UniqueConstraint(
                fields=["guest_token"],
                condition=Q(status=CartStatus.ACTIVE),
                name="uq_cart_active_guest",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status"], name="ix_cart_user_status"),
            models.Index(fields=["guest_token", "status"], name="ix_cart_guest_status"),
        ]

    def __str__(self):
        owner = self.user.email if self.user_id else f"guest:{self.guest_token}"
        return f"Cart({owner} [{self.status}])"


class CartItem(PublicUUIDModel, TimeStampedModel):
    """Line item referencing a VendorOffer inside a Cart (server price snapshot only)."""

    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
    )
    vendor_offer = models.ForeignKey(
        "catalog.VendorOffer",
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField()
    unit_price_snapshot = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "cart_cart_item"
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "vendor_offer"],
                name="uq_cart_item_cart_offer",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="ck_cart_item_qty_gte_1",
            ),
        ]

    def __str__(self):
        return f"CartItem(offer={self.vendor_offer_id}, qty={self.quantity})"
