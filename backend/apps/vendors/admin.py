"""Django Admin registrations for Vendor, VendorMembership, and onboarding applications."""

from django.contrib import admin

from .models import (
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
    VendorMembership,
)


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    """Admin configuration for Vendor organizations."""

    list_display = ("name", "slug", "status", "public_id", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "slug", "public_id")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(VendorMembership)
class VendorMembershipAdmin(admin.ModelAdmin):
    """Admin configuration for VendorMembership links."""

    list_display = ("user", "vendor", "role", "status", "is_default", "created_at")
    list_filter = ("status", "is_default", "role")
    search_fields = ("user__email", "vendor__name", "vendor__slug", "role__code")
    raw_id_fields = ("user", "vendor", "invited_by")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(VendorApplication)
class VendorApplicationAdmin(admin.ModelAdmin):
    """Admin configuration for VendorApplication records."""

    list_display = (
        "store_name",
        "legal_name",
        "applicant",
        "status",
        "submitted_at",
        "decided_at",
        "public_id",
    )
    list_filter = ("status", "business_type", "country")
    search_fields = ("store_name", "legal_name", "applicant__email", "public_id")
    raw_id_fields = ("applicant", "approved_vendor", "previous_application", "reviewed_by")
    readonly_fields = (
        "public_id",
        "status",
        "approved_vendor",
        "reviewed_by",
        "submitted_at",
        "reviewed_at",
        "decided_at",
        "created_at",
        "updated_at",
    )


@admin.register(VendorApplicationDocument)
class VendorApplicationDocumentAdmin(admin.ModelAdmin):
    """Admin configuration for private onboarding documents."""

    list_display = (
        "application",
        "document_type",
        "original_filename",
        "version",
        "review_status",
        "is_active",
        "created_at",
    )
    list_filter = ("document_type", "review_status", "is_active")
    search_fields = ("application__public_id", "original_filename", "public_id")
    raw_id_fields = ("application", "uploaded_by", "replaced_by")
    readonly_fields = ("public_id", "file_size", "content_type", "created_at", "updated_at")


@admin.register(VendorApplicationHistory)
class VendorApplicationHistoryAdmin(admin.ModelAdmin):
    """Read-only admin view for immutable application history."""

    list_display = ("application", "action", "from_status", "to_status", "actor", "created_at")
    list_filter = ("action", "to_status")
    search_fields = ("application__public_id", "actor__email", "note")
    raw_id_fields = ("application", "actor")
    readonly_fields = (
        "public_id",
        "application",
        "actor",
        "from_status",
        "to_status",
        "action",
        "note",
        "metadata",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
