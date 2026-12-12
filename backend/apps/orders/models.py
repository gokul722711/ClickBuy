"""Phase 3 checkout submission, idempotency, and Phase 4 order-handoff models."""

from decimal import Decimal

from django.conf import settings
from django.db import models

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
    shipping_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    tax_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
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
