"""Serializers for applicant and administrator vendor onboarding workflows."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import (
    BusinessType,
    DocumentType,
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
)

User = get_user_model()


class VendorSummarySerializer(serializers.ModelSerializer):
    """Minimal safe summary of an approved Vendor record."""

    class Meta:
        model = Vendor
        fields = ("public_id", "name", "slug", "status")
        read_only_fields = fields


class VendorApplicationDocumentSerializer(serializers.ModelSerializer):
    """Private document metadata serializer (never exposes storage paths or public URLs)."""

    replaced_by_public_id = serializers.UUIDField(
        source="replaced_by.public_id", read_only=True, allow_null=True
    )

    class Meta:
        model = VendorApplicationDocument
        fields = (
            "public_id",
            "document_type",
            "original_filename",
            "content_type",
            "file_size",
            "review_status",
            "review_notes",
            "version",
            "is_active",
            "replaced_by_public_id",
            "created_at",
        )
        read_only_fields = fields


class VendorApplicationDocumentUploadSerializer(serializers.Serializer):
    """Multipart upload validation for vendor supporting documents."""

    document_type = serializers.ChoiceField(choices=DocumentType.choices)
    file = serializers.FileField()


class VendorApplicationHistorySerializer(serializers.ModelSerializer):
    """Audit history entry serializer."""

    actor_public_id = serializers.UUIDField(
        source="actor.public_id", read_only=True, allow_null=True
    )
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = VendorApplicationHistory
        fields = (
            "public_id",
            "from_status",
            "to_status",
            "action",
            "note",
            "actor_public_id",
            "actor_email",
            "created_at",
        )
        read_only_fields = fields


class VendorApplicationWriteSerializer(serializers.Serializer):
    """Input validation for creating and updating DRAFT / INFO_REQUESTED applications."""

    legal_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    store_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    desired_slug = serializers.SlugField(max_length=200, required=False, allow_blank=True)
    business_type = serializers.ChoiceField(choices=BusinessType.choices, required=False)
    registration_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    business_email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    business_phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    address_line = serializers.CharField(required=False, allow_blank=True)
    postal_code = serializers.CharField(max_length=32, required=False, allow_blank=True)
    business_description = serializers.CharField(required=False, allow_blank=True)
    applicant_designation = serializers.CharField(max_length=120, required=False, allow_blank=True)


class ApplicantVendorApplicationSerializer(serializers.ModelSerializer):
    """Applicant-facing representation omitting internal admin review_notes."""

    approved_vendor = VendorSummarySerializer(read_only=True)
    previous_application_public_id = serializers.UUIDField(
        source="previous_application.public_id", read_only=True, allow_null=True
    )
    documents = VendorApplicationDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = VendorApplication
        fields = (
            "public_id",
            "status",
            "legal_name",
            "store_name",
            "desired_slug",
            "business_type",
            "registration_number",
            "business_email",
            "business_phone",
            "country",
            "state",
            "city",
            "address_line",
            "postal_code",
            "business_description",
            "applicant_designation",
            "info_requested_message",
            "rejection_reason",
            "submitted_at",
            "decided_at",
            "approved_vendor",
            "previous_application_public_id",
            "documents",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AdminVendorApplicationSerializer(serializers.ModelSerializer):
    """Administrator-facing representation including applicant, review notes, and history."""

    applicant_public_id = serializers.UUIDField(source="applicant.public_id", read_only=True)
    applicant_email = serializers.EmailField(source="applicant.email", read_only=True)
    applicant_full_name = serializers.CharField(source="applicant.full_name", read_only=True)
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email", read_only=True, allow_null=True
    )
    approved_vendor = VendorSummarySerializer(read_only=True)
    previous_application_public_id = serializers.UUIDField(
        source="previous_application.public_id", read_only=True, allow_null=True
    )
    documents = VendorApplicationDocumentSerializer(many=True, read_only=True)
    history = VendorApplicationHistorySerializer(many=True, read_only=True)

    class Meta:
        model = VendorApplication
        fields = (
            "public_id",
            "status",
            "applicant_public_id",
            "applicant_email",
            "applicant_full_name",
            "legal_name",
            "store_name",
            "desired_slug",
            "business_type",
            "registration_number",
            "business_email",
            "business_phone",
            "country",
            "state",
            "city",
            "address_line",
            "postal_code",
            "business_description",
            "applicant_designation",
            "submitted_at",
            "reviewed_by_email",
            "reviewed_at",
            "review_notes",
            "info_requested_message",
            "rejection_reason",
            "decided_at",
            "approved_vendor",
            "previous_application_public_id",
            "documents",
            "history",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AdminReviewActionSerializer(serializers.Serializer):
    """Optional internal review notes for start-review and approve actions."""

    review_notes = serializers.CharField(required=False, allow_blank=True, default="")


class AdminRequestInfoSerializer(serializers.Serializer):
    """Input validation for requesting additional information from an applicant."""

    message = serializers.CharField()
    review_notes = serializers.CharField(required=False, allow_blank=True, default="")


class AdminRejectApplicationSerializer(serializers.Serializer):
    """Input validation for rejecting a vendor application with a required reason."""

    rejection_reason = serializers.CharField()
    review_notes = serializers.CharField(required=False, allow_blank=True, default="")


class VendorRegisterSerializer(serializers.Serializer):
    """Atomic input validation for registering a vendor applicant account + initial application."""

    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    full_name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )

    legal_name = serializers.CharField(max_length=200)
    store_name = serializers.CharField(max_length=200)
    desired_slug = serializers.SlugField(
        max_length=200, required=False, allow_blank=True, default=""
    )
    business_type = serializers.ChoiceField(choices=BusinessType.choices)
    registration_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    business_email = serializers.EmailField(max_length=254)
    business_phone = serializers.CharField(max_length=32)
    country = serializers.CharField(max_length=100, default="India")
    state = serializers.CharField(max_length=100)
    city = serializers.CharField(max_length=100)
    address_line = serializers.CharField()
    postal_code = serializers.CharField(max_length=32)
    business_description = serializers.CharField(
        required=False, allow_blank=True, default=""
    )
    applicant_designation = serializers.CharField(max_length=120)

    def validate_email(self, value):
        normalized = User.objects.normalize_email(value)
        if not normalized:
            raise serializers.ValidationError("A valid email address is required.")
        return normalized

    def validate_full_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Full name is required.")
        return cleaned

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def validate(self, attrs):
        required_business_fields = (
            "legal_name",
            "store_name",
            "business_email",
            "business_phone",
            "country",
            "state",
            "city",
            "address_line",
            "postal_code",
            "applicant_designation",
        )
        errors = {}
        for field_name in required_business_fields:
            raw = attrs.get(field_name, "")
            cleaned = str(raw).strip()
            if not cleaned:
                errors[field_name] = ["This field may not be blank."]
            else:
                attrs[field_name] = cleaned

        for optional_field in (
            "phone_number",
            "desired_slug",
            "registration_number",
            "business_description",
        ):
            if optional_field in attrs and attrs[optional_field] is not None:
                attrs[optional_field] = str(attrs[optional_field]).strip()

        if errors:
            raise serializers.ValidationError(errors)
        return attrs
