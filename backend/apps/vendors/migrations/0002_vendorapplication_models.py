# Generated manually for Task 3C without touching local clickbuy database

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import apps.vendors.validators


class Migration(migrations.Migration):

    dependencies = [
        ("vendors", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="VendorApplication",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "public_id",
                    models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("submitted", "Submitted"),
                            ("under_review", "Under Review"),
                            ("info_requested", "Information Requested"),
                            ("approved", "Approved"),
                            ("rejected", "Rejected"),
                        ],
                        db_index=True,
                        default="draft",
                        max_length=24,
                    ),
                ),
                ("legal_name", models.CharField(blank=True, max_length=200)),
                ("store_name", models.CharField(blank=True, max_length=200)),
                ("desired_slug", models.SlugField(blank=True, max_length=200)),
                (
                    "business_type",
                    models.CharField(
                        choices=[
                            ("individual", "Individual / Sole Trader"),
                            ("sole_proprietorship", "Sole Proprietorship"),
                            ("partnership", "Partnership"),
                            ("llp", "Limited Liability Partnership (LLP)"),
                            ("private_limited", "Private Limited Company"),
                            ("public_limited", "Public Limited Company"),
                            ("other", "Other"),
                        ],
                        default="individual",
                        max_length=40,
                    ),
                ),
                ("registration_number", models.CharField(blank=True, max_length=100)),
                ("business_email", models.EmailField(blank=True, max_length=254)),
                ("business_phone", models.CharField(blank=True, max_length=32)),
                ("country", models.CharField(default="India", max_length=100)),
                ("state", models.CharField(blank=True, max_length=100)),
                ("city", models.CharField(blank=True, max_length=100)),
                ("address_line", models.TextField(blank=True)),
                ("postal_code", models.CharField(blank=True, max_length=32)),
                ("business_description", models.TextField(blank=True)),
                ("applicant_designation", models.CharField(blank=True, max_length=120)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_notes", models.TextField(blank=True)),
                ("info_requested_message", models.TextField(blank=True)),
                ("rejection_reason", models.TextField(blank=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                (
                    "applicant",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="vendor_applications",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "approved_vendor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="applications",
                        to="vendors.vendor",
                    ),
                ),
                (
                    "previous_application",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reapplications",
                        to="vendors.vendorapplication",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_vendor_applications",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "vendors_vendor_application",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="VendorApplicationDocument",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "public_id",
                    models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True),
                ),
                (
                    "document_type",
                    models.CharField(
                        choices=[
                            ("business_registration", "Business Registration Certificate"),
                            ("tax_certificate", "Tax / GST Certificate"),
                            ("identity_proof", "Applicant Identity Proof"),
                            ("address_proof", "Business Address Proof"),
                            ("bank_proof", "Bank Account Proof"),
                            ("other", "Other Supporting Document"),
                        ],
                        db_index=True,
                        max_length=40,
                    ),
                ),
                (
                    "file",
                    models.FileField(
                        storage=apps.vendors.validators.get_private_storage,
                        upload_to=apps.vendors.validators.vendor_document_upload_path,
                    ),
                ),
                ("original_filename", models.CharField(max_length=255)),
                ("content_type", models.CharField(max_length=100)),
                ("file_size", models.PositiveIntegerField()),
                (
                    "review_status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending Review"),
                            ("accepted", "Accepted"),
                            ("rejected", "Rejected"),
                            ("superseded", "Superseded"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("review_notes", models.TextField(blank=True)),
                ("version", models.PositiveIntegerField(default=1)),
                ("is_active", models.BooleanField(db_index=True, default=True)),
                (
                    "application",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="documents",
                        to="vendors.vendorapplication",
                    ),
                ),
                (
                    "replaced_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="replaces",
                        to="vendors.vendorapplicationdocument",
                    ),
                ),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="uploaded_vendor_documents",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "vendors_vendor_application_document",
                "ordering": ["document_type", "-version", "-created_at"],
            },
        ),
        migrations.CreateModel(
            name="VendorApplicationHistory",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "public_id",
                    models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True),
                ),
                ("from_status", models.CharField(blank=True, max_length=24)),
                ("to_status", models.CharField(max_length=24)),
                ("action", models.CharField(max_length=40)),
                ("note", models.TextField(blank=True)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="vendor_application_actions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "application",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="history",
                        to="vendors.vendorapplication",
                    ),
                ),
            ],
            options={
                "db_table": "vendors_vendor_application_history",
                "ordering": ["created_at", "id"],
            },
        ),
        migrations.AddIndex(
            model_name="vendorapplication",
            index=models.Index(
                fields=["applicant", "status"], name="ix_vendors_app_applicant_st"
            ),
        ),
        migrations.AddIndex(
            model_name="vendorapplication",
            index=models.Index(
                fields=["status", "submitted_at"], name="ix_vendors_app_status_sub"
            ),
        ),
        migrations.AddConstraint(
            model_name="vendorapplication",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("status__in", ["draft", "submitted", "under_review", "info_requested"])
                ),
                fields=("applicant",),
                name="uq_vendors_app_active_per_user",
            ),
        ),
        migrations.AddIndex(
            model_name="vendorapplicationdocument",
            index=models.Index(
                fields=["application", "document_type", "is_active"],
                name="ix_vendors_doc_app_type_act",
            ),
        ),
        migrations.AddIndex(
            model_name="vendorapplicationhistory",
            index=models.Index(
                fields=["application", "created_at"], name="ix_vendors_hist_app_ts"
            ),
        ),
    ]
