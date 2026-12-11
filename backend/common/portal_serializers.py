"""Serializers for portal discovery and server-side context selection."""

from rest_framework import serializers

from .permissions import PortalType


class PortalSelectSerializer(serializers.Serializer):
    """Input validation for selecting a portal context."""

    portal = serializers.ChoiceField(choices=PortalType.ALL)
    vendor_public_id = serializers.UUIDField(required=False, allow_null=True)


class VendorContextSelectSerializer(serializers.Serializer):
    """Input validation for selecting or switching an active vendor context."""

    vendor_public_id = serializers.UUIDField()
