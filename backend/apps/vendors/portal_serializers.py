"""Serializers for post-approval vendor profile, staff members, and admin vendor governance."""

from rest_framework import serializers

from .models import MembershipStatus, Vendor, VendorMembership


class VendorProfileSerializer(serializers.ModelSerializer):
    """Read/write business profile representation for an approved Vendor."""

    class Meta:
        model = Vendor
        fields = (
            "public_id",
            "name",
            "slug",
            "status",
            "legal_name",
            "business_email",
            "business_phone",
            "country",
            "state",
            "city",
            "address_line",
            "postal_code",
            "description",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("public_id", "slug", "status", "created_at", "updated_at")


class VendorMemberReadSerializer(serializers.ModelSerializer):
    """Read representation of a VendorMembership entry."""

    user_public_id = serializers.UUIDField(source="user.public_id", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)
    role_code = serializers.CharField(source="role.code", read_only=True)
    role_name = serializers.SerializerMethodField()

    class Meta:
        model = VendorMembership
        fields = (
            "public_id",
            "user_public_id",
            "user_email",
            "user_full_name",
            "role_code",
            "role_name",
            "status",
            "is_default",
            "created_at",
        )
        read_only_fields = fields

    def get_role_name(self, obj):
        return obj.role.get_localized_name(self.context.get("language"))


class VendorMemberAddSerializer(serializers.Serializer):
    """Input validation for adding a vendor team member."""

    email = serializers.EmailField(max_length=254)
    role_code = serializers.SlugField(max_length=64)


class VendorMemberUpdateSerializer(serializers.Serializer):
    """Input validation for updating a vendor team member's role or status."""

    role_code = serializers.SlugField(max_length=64, required=False)
    status = serializers.ChoiceField(choices=MembershipStatus.choices, required=False)


class AdminVendorSuspendSerializer(serializers.Serializer):
    """Input validation for suspending an approved vendor."""

    reason = serializers.CharField()


class AdminVendorReactivateSerializer(serializers.Serializer):
    """Optional note when reactivating a suspended vendor."""

    note = serializers.CharField(required=False, allow_blank=True, default="")
