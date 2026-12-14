"""Read-only administrative visibility for DemoImportBatch and DemoImportRecord."""

from django.contrib import admin

from .models import DemoImportBatch, DemoImportRecord


@admin.register(DemoImportBatch)
class DemoImportBatchAdmin(admin.ModelAdmin):
    list_display = ("batch_id", "manifest_version", "status", "started_at", "completed_at")
    list_filter = ("status",)
    search_fields = ("batch_id", "manifest_version", "manifest_sha256")
    readonly_fields = (
        "public_id",
        "batch_id",
        "manifest_version",
        "manifest_sha256",
        "status",
        "started_at",
        "completed_at",
        "summary_json",
        "metadata_json",
        "created_at",
        "updated_at",
    )


@admin.register(DemoImportRecord)
class DemoImportRecordAdmin(admin.ModelAdmin):
    list_display = (
        "batch",
        "entity_type",
        "external_id",
        "target_model",
        "target_pk",
        "is_owned_by_batch",
        "classification",
    )
    list_filter = ("entity_type", "is_owned_by_batch", "classification")
    search_fields = ("external_id", "target_pk", "target_public_id", "source_name")
    readonly_fields = (
        "public_id",
        "batch",
        "entity_type",
        "external_id",
        "target_app_label",
        "target_model",
        "target_public_id",
        "target_pk",
        "is_owned_by_batch",
        "classification",
        "source_name",
        "source_url",
        "metadata_license",
        "image_license",
        "attribution_text",
        "media_relative_path",
        "payload_sha256",
        "created_at",
        "updated_at",
    )
