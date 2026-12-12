"""Serializers for shopping cart item mutations and validation."""

from rest_framework import serializers


class CartItemAddSerializer(serializers.Serializer):
    """Input validation for adding a vendor offer to guest or customer cart."""

    vendor_offer_public_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, default=1)


class CartItemUpdateSerializer(serializers.Serializer):
    """Input validation for updating cart item quantity."""

    quantity = serializers.IntegerField(min_value=1)


class CartValidateSerializer(serializers.Serializer):
    """Optional flag to sync unit price snapshots during cart validation."""

    sync_prices = serializers.BooleanField(required=False, default=True)
