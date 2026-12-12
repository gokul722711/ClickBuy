"""Shared abstract base models for ClickBuy."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base providing creation and modification timestamps."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PublicUUIDModel(models.Model):
    """Abstract base providing a non-sequential public UUID identifier (R-01)."""

    public_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )

    class Meta:
        abstract = True


class AuditLog(PublicUUIDModel, TimeStampedModel):
    """Immutable platform-wide audit record for security, RBAC, vendor, and moderation actions."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=80, db_index=True)
    target_id = models.CharField(max_length=120, db_index=True)
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "common_audit_log"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["target_type", "target_id"], name="ix_common_audit_target"),
            models.Index(fields=["action", "created_at"], name="ix_common_audit_action_ts"),
        ]

    def save(self, *args, **kwargs):
        """Enforce append-only immutability once persisted."""
        if self.pk is not None:
            raise ValidationError("AuditLog entries are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.action} ({self.target_type}:{self.target_id})"


class Notification(PublicUUIDModel, TimeStampedModel):
    """Persistent platform/vendor/customer notification record (low-stock, moderation, orders)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    vendor = models.ForeignKey(
        "vendors.Vendor",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    notification_type = models.CharField(max_length=60, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    payload = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "common_notification"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["user", "is_read", "created_at"], name="ix_common_notif_user_read"
            ),
            models.Index(fields=["vendor", "notification_type"], name="ix_common_notif_vend_type"),
        ]

    def __str__(self):
        return f"Notification({self.notification_type} -> {self.user.email})"
