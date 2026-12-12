"""Shipping profile, shipment, and immutable manual tracking event models."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from common.models import PublicUUIDModel, TimeStampedModel


class ShipmentStatus(models.TextChoices):
    """Supported manual shipment tracking milestones."""

    LABEL_CREATED = "label_created", "Label Created"
    DISPATCHED = "dispatched", "Dispatched"
    IN_TRANSIT = "in_transit", "In Transit"
    OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
    DELIVERED = "delivered", "Delivered"
    FAILED_ATTEMPT = "failed_attempt", "Failed Delivery Attempt"
    RETURNED_TO_SENDER = "returned_to_sender", "Returned to Sender"


class VendorShippingProfile(PublicUUIDModel, TimeStampedModel):
    """Vendor-configured fulfillment defaults (supports Phase 2 storefronts cleanly)."""

    vendor = models.OneToOneField(
        "vendors.Vendor",
        on_delete=models.CASCADE,
        related_name="shipping_profile",
    )
    default_carrier_name = models.CharField(max_length=120, blank=True, default="")
    handling_time_days = models.PositiveSmallIntegerField(default=2)
    estimated_delivery_min_days = models.PositiveSmallIntegerField(default=3)
    estimated_delivery_max_days = models.PositiveSmallIntegerField(default=7)
    shipping_origin_city = models.CharField(max_length=120, blank=True, default="")
    shipping_origin_state = models.CharField(max_length=120, blank=True, default="")
    shipping_origin_postal_code = models.CharField(max_length=24, blank=True, default="")
    shipping_origin_country = models.CharField(max_length=64, default="IN")
    support_email = models.EmailField(blank=True, default="")
    support_phone = models.CharField(max_length=32, blank=True, default="")
    shipping_instructions = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "shipping_vendor_profile"
        constraints = [
            models.CheckConstraint(
                condition=Q(estimated_delivery_min_days__lte=F("estimated_delivery_max_days")),
                name="ck_ship_prof_est_range",
            ),
        ]

    def __str__(self):
        return f"ShippingProfile({self.vendor.slug})"


class Shipment(PublicUUIDModel, TimeStampedModel):
    """Vendor-managed shipment tracking a VendorOrder dispatch."""

    vendor_order = models.ForeignKey(
        "orders.VendorOrder",
        on_delete=models.CASCADE,
        related_name="shipments",
    )
    vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.PROTECT,
        related_name="shipments",
    )
    shipment_number = models.CharField(max_length=48, unique=True)
    carrier_name = models.CharField(max_length=120)
    service_level = models.CharField(max_length=80, blank=True, default="standard")
    tracking_number = models.CharField(max_length=120, db_index=True)
    tracking_url = models.URLField(max_length=500, blank=True, default="")
    status = models.CharField(
        max_length=24,
        choices=ShipmentStatus.choices,
        default=ShipmentStatus.DISPATCHED,
        db_index=True,
    )
    shipped_at = models.DateTimeField(null=True, blank=True)
    estimated_delivery_start = models.DateField(null=True, blank=True)
    estimated_delivery_end = models.DateField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_shipments",
    )

    class Meta:
        db_table = "shipping_shipment"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["vendor", "status"], name="ix_ship_vendor_status"),
            models.Index(fields=["vendor_order", "created_at"], name="ix_ship_vo_ts"),
        ]

    def __str__(self):
        return f"Shipment({self.shipment_number} [{self.status}])"


class ShipmentEvent(PublicUUIDModel, TimeStampedModel):
    """Append-only manual tracking checkpoint for a Shipment."""

    shipment = models.ForeignKey(
        Shipment,
        on_delete=models.CASCADE,
        related_name="events",
    )
    status = models.CharField(max_length=24, choices=ShipmentStatus.choices)
    location = models.CharField(max_length=160, blank=True, default="")
    description = models.TextField(blank=True, default="")
    occurred_at = models.DateTimeField()
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_shipment_events",
    )

    class Meta:
        db_table = "shipping_shipment_event"
        ordering = ["occurred_at", "id"]
        indexes = [
            models.Index(fields=["shipment", "occurred_at"], name="ix_ship_evt_ts"),
        ]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("ShipmentEvent entries are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"ShipmentEvent({self.shipment.shipment_number} -> {self.status})"
