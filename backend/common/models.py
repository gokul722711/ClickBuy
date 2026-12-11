"""Shared abstract base models for ClickBuy."""

import uuid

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
