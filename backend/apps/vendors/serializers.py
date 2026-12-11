"""Serializers for applicant and administrator vendor onboarding workflows."""

from rest_framework import serializers

from .models import (
    BusinessType,
    DocumentType,
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
)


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
