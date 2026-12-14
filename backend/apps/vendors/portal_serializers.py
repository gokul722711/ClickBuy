"""Serializers for post-approval vendor profile, staff members, and admin vendor governance."""

from rest_framework import serializers

from .models import MembershipStatus, Vendor, VendorMembership


class VendorProfileSerializer(serializers.ModelSerializer):
    """Read/write business profile representation for an approved Vendor."""

    approval_info = serializers.SerializerMethodField()
    shipping_profile = serializers.SerializerMethodField()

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
            "approval_info",
            "shipping_profile",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "public_id",
            "slug",
            "status",
            "approval_info",
            "shipping_profile",
            "created_at",
            "updated_at",
        )

    def get_approval_info(self, obj):
        from .models import ApplicationStatus

        app = (
            obj.applications.filter(status=ApplicationStatus.APPROVED)
            .order_by("-decided_at", "-id")
            .first()
        )
        if app is None:
            return None
        return {
            "application_public_id": str(app.public_id),
            "approved_at": app.decided_at,
        }

    def get_shipping_profile(self, obj):
        profile = getattr(obj, "shipping_profile", None)
        if profile is None:
            return None
        return {
            "public_id": str(profile.public_id),
            "default_carrier_name": profile.default_carrier_name,
            "handling_time_days": profile.handling_time_days,
            "estimated_delivery_min_days": profile.estimated_delivery_min_days,
            "estimated_delivery_max_days": profile.estimated_delivery_max_days,
            "is_active": profile.is_active,
        }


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
    """Input validation for adding or inviting a vendor team member."""

    email = serializers.EmailField(max_length=254)
    role_code = serializers.SlugField(max_length=64)
    status = serializers.ChoiceField(
        choices=(MembershipStatus.ACTIVE, MembershipStatus.INVITED),
        required=False,
        default=MembershipStatus.ACTIVE,
    )


class VendorMemberUpdateSerializer(serializers.Serializer):
    """Input validation for updating a vendor team member's role or status."""

    role_code = serializers.SlugField(max_length=64, required=False)
    status = serializers.ChoiceField(choices=MembershipStatus.choices, required=False)


class VendorInvitationReadSerializer(serializers.ModelSerializer):
    """Pending invitation representation exposed strictly to the invited user."""

    vendor_public_id = serializers.UUIDField(source="vendor.public_id", read_only=True)
    vendor_name = serializers.CharField(source="vendor.name", read_only=True)
    vendor_slug = serializers.SlugField(source="vendor.slug", read_only=True)
    role_code = serializers.CharField(source="role.code", read_only=True)
    role_name = serializers.SerializerMethodField()
    invited_by_email = serializers.EmailField(
        source="invited_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = VendorMembership
        fields = (
            "public_id",
            "vendor_public_id",
            "vendor_name",
            "vendor_slug",
            "role_code",
            "role_name",
            "status",
            "invited_by_email",
            "created_at",
        )
        read_only_fields = fields

    def get_role_name(self, obj):
        return obj.role.get_localized_name(self.context.get("language"))


class AdminVendorSuspendSerializer(serializers.Serializer):
    """Input validation for suspending an approved vendor."""

    reason = serializers.CharField()


class AdminVendorReactivateSerializer(serializers.Serializer):
    """Optional note when reactivating a suspended vendor."""

    note = serializers.CharField(required=False, allow_blank=True, default="")
