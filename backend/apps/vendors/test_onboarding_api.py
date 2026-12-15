"""Isolated API, RBAC, storage, and workflow tests for Task 3C vendor onboarding."""

import io
import os
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.vendors.models import (
    ApplicationStatus,
    MembershipStatus,
    Vendor,
    VendorApplication,
    VendorApplicationDocument,
    VendorApplicationHistory,
    VendorMembership,
    VendorStatus,
)

User = get_user_model()


def _make_pdf_file(name="certificate.pdf", content=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def _make_png_file(name="id_card.png"):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(20, 120, 90)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def _valid_business_payload(**overrides):
    data = {
        "legal_name": "Kaveri Electronics Pvt Ltd",
        "store_name": "Kaveri Tech",
        "desired_slug": "kaveri-tech",
        "business_type": "private_limited",
        "registration_number": "",  # Optional
        "business_email": "ops@kaveritech.in",
        "business_phone": "+919876500001",
        "country": "India",
        "state": "Karnataka",
        "city": "Bengaluru",
        "address_line": "42 MG Road",
        "postal_code": "560001",
        "business_description": "Consumer electronics reseller",
        "applicant_designation": "Director",
    }
    data.update(overrides)
    return data


class VendorOnboardingWorkflowTests(TestCase):
    """Verify full onboarding lifecycle, isolation, document security, RBAC, and idempotency."""

    def setUp(self):
        self.temp_private_dir = tempfile.mkdtemp(prefix="clickbuy_test_private_")
        self.storages_override = override_settings(
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
                "private": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                    "OPTIONS": {"location": self.temp_private_dir, "base_url": None},
                },
            }
        )
        self.storages_override.enable()

        self.applicant = User.objects.create_user(
            email="applicant@example.com",
            password="StrongPassword!2026",
            full_name="Aarav Mehta",
            is_email_verified=True,
        )
        CustomerProfile.objects.create(user=self.applicant)
        customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        UserRole.objects.create(user=self.applicant, role=customer_role)

        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPassword!2026",
            full_name="Other Customer",
            is_email_verified=True,
        )

        # is_staff=True WITHOUT platform RBAC role must NOT grant admin review access
        self.staff_without_rbac = User.objects.create_user(
            email="staffonly@example.com",
            password="StrongPassword!2026",
            is_staff=True,
        )

        # Finance admin lacks platform.vendors.review permission
        self.finance_admin = User.objects.create_user(
            email="financeadmin@example.com",
            password="StrongPassword!2026",
        )
        finance_role = Role.objects.get(code="finance_administrator", scope=RBACScope.PLATFORM)
        UserRole.objects.create(user=self.finance_admin, role=finance_role)

        # Operations admin holds platform.vendors.review permission (and is_staff=False!)
        self.ops_admin = User.objects.create_user(
            email="opsadmin@example.com",
            password="StrongPassword!2026",
            full_name="Ops Reviewer",
            is_staff=False,
        )
        ops_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)
        UserRole.objects.create(user=self.ops_admin, role=ops_role)

        self.list_create_url = reverse("vendor-application-list-create")
        self.admin_list_url = reverse("admin-vendor-application-list")

    def tearDown(self):
        self.storages_override.disable()
        shutil.rmtree(self.temp_private_dir, ignore_errors=True)

    def test_applicant_create_draft_update_and_isolation(self):
        client = APIClient()
        # Unauthenticated rejected
        self.assertEqual(client.post(self.list_create_url, {}, format="json").status_code, 403)

        client.force_authenticate(user=self.applicant)
        create_res = client.post(
            self.list_create_url,
            {"legal_name": "Kaveri Electronics", "store_name": "Kaveri"},
            format="json",
        )
        self.assertEqual(create_res.status_code, 201, create_res.data)
        app_uuid = create_res.json()["public_id"]
        self.assertEqual(create_res.json()["status"], ApplicationStatus.DRAFT)
        self.assertEqual(VendorMembership.objects.filter(user=self.applicant).count(), 0)

        # Duplicate active draft prevented
        dup_res = client.post(self.list_create_url, {"store_name": "Second"}, format="json")
        self.assertEqual(dup_res.status_code, 409)

        # Draft update succeeds
        detail_url = reverse("vendor-application-detail", kwargs={"application_uuid": app_uuid})
        patch_res = client.patch(detail_url, _valid_business_payload(), format="json")
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["store_name"], "Kaveri Tech")

        # Cross-applicant isolation: other_user sees 0 apps and 404 on detail/patch/submit
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_user)
        self.assertEqual(other_client.get(self.list_create_url).json()["results"], [])
        self.assertEqual(other_client.get(detail_url).status_code, 404)
        self.assertEqual(
            other_client.patch(detail_url, {"store_name": "Hijack"}, format="json").status_code,
            404,
        )
        submit_url = reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})
        self.assertEqual(other_client.post(submit_url).status_code, 404)

    def test_submission_requires_verified_email_complete_fields_and_locks_edits(self):
        unverified = User.objects.create_user(
            email="unverified@example.com",
            password="StrongPassword!2026",
            is_email_verified=False,
        )
        client = APIClient()
        client.force_authenticate(user=unverified)
        res = client.post(self.list_create_url, _valid_business_payload(), format="json")
        app_uuid = res.json()["public_id"]
        submit_url = reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})

        # Unverified applicant cannot submit
        self.assertEqual(client.post(submit_url).status_code, 403)

        # Incomplete draft cannot submit even when verified
        unverified.is_email_verified = True
        unverified.save(update_fields=["is_email_verified"])
        detail_url = reverse("vendor-application-detail", kwargs={"application_uuid": app_uuid})
        client.patch(detail_url, {"city": ""}, format="json")
        incomplete_res = client.post(submit_url)
        self.assertEqual(incomplete_res.status_code, 400)
        self.assertIn("city", incomplete_res.json()["error"]["details"])

        # Complete draft submits cleanly (registration_number remains optional)
        client.patch(detail_url, {"city": "Pune"}, format="json")
        ok_submit = client.post(submit_url)
        self.assertEqual(ok_submit.status_code, 200)
        self.assertEqual(ok_submit.json()["status"], ApplicationStatus.SUBMITTED)
        self.assertEqual(VendorMembership.objects.filter(user=unverified).count(), 0)
        self.assertEqual(len(mail.outbox), 1)

        # Submitted application cannot be freely edited or resubmitted
        self.assertEqual(
            client.patch(detail_url, {"store_name": "Changed"}, format="json").status_code,
            400,
        )
        self.assertEqual(client.post(submit_url).status_code, 400)

    def test_document_upload_validation_replacement_isolation_and_private_access(self):
        client = APIClient()
        client.force_authenticate(user=self.applicant)
        app_uuid = client.post(
            self.list_create_url, _valid_business_payload(), format="json"
        ).json()["public_id"]
        docs_url = reverse(
            "vendor-application-document-list-upload",
            kwargs={"application_uuid": app_uuid},
        )

        # Reject executable / invalid extension
        bad_ext = client.post(
            docs_url,
            {
                "document_type": "identity_proof",
                "file": SimpleUploadedFile("payload.exe", b"MZ...", content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(bad_ext.status_code, 400)

        # Reject spoofed PDF bytes
        spoofed_pdf = client.post(
            docs_url,
            {
                "document_type": "identity_proof",
                "file": SimpleUploadedFile(
                    "fake.pdf", b"not-a-real-pdf", content_type="application/pdf"
                ),
            },
            format="multipart",
        )
        self.assertEqual(spoofed_pdf.status_code, 400)

        # Reject oversized document
        with override_settings(VENDOR_DOCUMENT_MAX_BYTES=10):
            oversized = client.post(
                docs_url,
                {"document_type": "identity_proof", "file": _make_pdf_file()},
                format="multipart",
            )
            self.assertEqual(oversized.status_code, 400)

        # Valid upload sanitizes traversal name and hides file path/URL
        ok_upload = client.post(
            docs_url,
            {
                "document_type": "identity_proof",
                "file": _make_pdf_file(name="../../secret_doc.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(ok_upload.status_code, 201, ok_upload.data)
        doc1_data = ok_upload.json()
        self.assertEqual(doc1_data["original_filename"], "secret_doc.pdf")
        self.assertEqual(doc1_data["version"], 1)
        self.assertNotIn("file", doc1_data)
        self.assertNotIn("url", doc1_data)

        doc1_obj = VendorApplicationDocument.objects.get(public_id=doc1_data["public_id"])
        self.assertNotIn("secret_doc", os.path.basename(doc1_obj.file.name))
        self.assertTrue(doc1_obj.file.name.startswith(f"vendor-applications/{app_uuid}/"))
        self.assertTrue(
            os.path.abspath(doc1_obj.file.path).startswith(
                os.path.abspath(self.temp_private_dir) + os.sep
            )
        )

        # Replacement upload preserves v1 as superseded and increments version to v2
        ok_replace = client.post(
            docs_url,
            {"document_type": "identity_proof", "file": _make_png_file("passport.png")},
            format="multipart",
        )
        self.assertEqual(ok_replace.status_code, 201)
        doc2_data = ok_replace.json()
        self.assertEqual(doc2_data["version"], 2)
        doc1_obj.refresh_from_db()
        self.assertFalse(doc1_obj.is_active)
        self.assertEqual(doc1_obj.review_status, "superseded")
        self.assertEqual(str(doc1_obj.replaced_by.public_id), doc2_data["public_id"])

        # Cross-applicant cannot list, download, or delete documents
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_user)
        dl_url = reverse(
            "vendor-application-document-download",
            kwargs={"application_uuid": app_uuid, "document_uuid": doc2_data["public_id"]},
        )
        del_url = reverse(
            "vendor-application-document-detail",
            kwargs={"application_uuid": app_uuid, "document_uuid": doc2_data["public_id"]},
        )
        self.assertEqual(other_client.get(docs_url).status_code, 404)
        self.assertEqual(other_client.get(dl_url).status_code, 404)
        self.assertEqual(other_client.delete(del_url).status_code, 404)

        # Applicant can download own private document
        dl_res = client.get(dl_url)
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res["X-Content-Type-Options"], "nosniff")

        # Authorized admin can download private document
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.ops_admin)
        admin_dl_url = reverse(
            "admin-vendor-application-document-download",
            kwargs={"application_uuid": app_uuid, "document_uuid": doc2_data["public_id"]},
        )
        self.assertEqual(admin_client.get(admin_dl_url).status_code, 200)

        # Applicant can delete unreviewed draft doc, but not after submission
        client.post(
            reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})
        )
        self.assertEqual(client.delete(del_url).status_code, 400)

    def test_rbac_enforcement_and_review_info_request_approval_idempotency(self):
        app_client = APIClient()
        app_client.force_authenticate(user=self.applicant)
        app_uuid = app_client.post(
            self.list_create_url, _valid_business_payload(), format="json"
        ).json()["public_id"]
        app_client.post(
            reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})
        )

        review_url = reverse(
            "admin-vendor-application-review", kwargs={"application_uuid": app_uuid}
        )
        info_url = reverse(
            "admin-vendor-application-request-info", kwargs={"application_uuid": app_uuid}
        )
        approve_url = reverse(
            "admin-vendor-application-approve", kwargs={"application_uuid": app_uuid}
        )
        admin_detail_url = reverse(
            "admin-vendor-application-detail", kwargs={"application_uuid": app_uuid}
        )

        # Applicant, is_staff-without-RBAC, and finance_admin cannot access admin review routes
        for unauthorized_user in (self.applicant, self.staff_without_rbac, self.finance_admin):
            c = APIClient()
            c.force_authenticate(user=unauthorized_user)
            self.assertEqual(c.get(self.admin_list_url).status_code, 403)
            self.assertEqual(c.get(admin_detail_url).status_code, 403)
            self.assertEqual(c.post(review_url, {}, format="json").status_code, 403)
            self.assertEqual(c.post(approve_url, {}, format="json").status_code, 403)

        # Authorized ops_admin moves SUBMITTED -> UNDER_REVIEW -> INFO_REQUESTED
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.ops_admin)
        r1 = admin_client.post(
            review_url, {"review_notes": "Initial checks started"}, format="json"
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["status"], ApplicationStatus.UNDER_REVIEW)

        r_info = admin_client.post(
            info_url, {"message": "Please clarify warehouse city."}, format="json"
        )
        self.assertEqual(r_info.status_code, 200)
        self.assertEqual(r_info.json()["status"], ApplicationStatus.INFO_REQUESTED)

        # Applicant edits while INFO_REQUESTED and resubmits
        detail_url = reverse("vendor-application-detail", kwargs={"application_uuid": app_uuid})
        self.assertEqual(
            app_client.patch(detail_url, {"city": "Mysuru"}, format="json").status_code, 200
        )
        resub = app_client.post(
            reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})
        )
        self.assertEqual(resub.status_code, 200)
        self.assertEqual(resub.json()["status"], ApplicationStatus.SUBMITTED)

        # Approve atomically creates Vendor + active VendorMembership(vendor_owner)
        mail.outbox.clear()
        approved = admin_client.post(
            approve_url, {"review_notes": "Verified business."}, format="json"
        )
        self.assertEqual(approved.status_code, 200)
        approved_data = approved.json()
        self.assertEqual(approved_data["status"], ApplicationStatus.APPROVED)
        self.assertEqual(approved_data["approved_vendor"]["status"], VendorStatus.APPROVED)
        self.assertEqual(len(mail.outbox), 1)

        vendor = Vendor.objects.get(public_id=approved_data["approved_vendor"]["public_id"])
        membership = VendorMembership.objects.get(user=self.applicant, vendor=vendor)
        self.assertEqual(membership.role.code, "vendor_owner")
        self.assertEqual(membership.status, MembershipStatus.ACTIVE)

        # Applicant still keeps CustomerProfile and registered_customer role simultaneously
        self.assertTrue(hasattr(self.applicant, "customer_profile"))
        self.assertTrue(
            self.applicant.user_roles.filter(role__code="registered_customer").exists()
        )

        # Retrying approval is idempotent (no duplicate Vendor or VendorMembership)
        retry = admin_client.post(approve_url, {}, format="json")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(Vendor.objects.count(), 1)
        self.assertEqual(VendorMembership.objects.filter(user=self.applicant).count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_rejection_requires_reason_preserves_history_and_allows_reapplication(self):
        app_client = APIClient()
        app_client.force_authenticate(user=self.applicant)
        app_uuid = app_client.post(
            self.list_create_url, _valid_business_payload(), format="json"
        ).json()["public_id"]
        app_client.post(
            reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})
        )

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.ops_admin)
        reject_url = reverse(
            "admin-vendor-application-reject", kwargs={"application_uuid": app_uuid}
        )

        # Blank rejection reason denied
        bad_reject = admin_client.post(reject_url, {"rejection_reason": "   "}, format="json")
        self.assertEqual(bad_reject.status_code, 400)

        # Valid rejection stores reason, creates no Vendor/VendorMembership, preserves history
        ok_reject = admin_client.post(
            reject_url,
            {"rejection_reason": "Incomplete address proof"},
            format="json",
        )
        self.assertEqual(ok_reject.status_code, 200)
        self.assertEqual(ok_reject.json()["status"], ApplicationStatus.REJECTED)
        self.assertEqual(ok_reject.json()["rejection_reason"], "Incomplete address proof")
        self.assertEqual(Vendor.objects.count(), 0)
        self.assertEqual(VendorMembership.objects.count(), 0)

        # Controlled reapplication links previous rejected application without overwriting it
        reapply_res = app_client.post(
            self.list_create_url,
            _valid_business_payload(store_name="Kaveri Tech v2"),
            format="json",
        )
        self.assertEqual(reapply_res.status_code, 201)
        self.assertEqual(reapply_res.json()["previous_application_public_id"], app_uuid)
        self.assertEqual(VendorApplication.objects.filter(applicant=self.applicant).count(), 2)

    def test_csrf_enforced_on_vendor_onboarding_mutations(self):
        csrf_client = APIClient(enforce_csrf_checks=True)
        csrf_res = csrf_client.get(reverse("auth-csrf"))
        csrf_token = csrf_res.cookies["csrftoken"].value

        csrf_client.post(
            reverse("auth-login"),
            {"email": "applicant@example.com", "password": "StrongPassword!2026"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        # POST without CSRF token rejected
        blocked = csrf_client.post(
            self.list_create_url, _valid_business_payload(), format="json"
        )
        self.assertEqual(blocked.status_code, 403)

        # POST with rotated CSRF token succeeds
        rotated = csrf_client.cookies["csrftoken"].value
        allowed = csrf_client.post(
            self.list_create_url,
            _valid_business_payload(),
            format="json",
            HTTP_X_CSRFTOKEN=rotated,
        )
        self.assertEqual(allowed.status_code, 201)

    def test_atomic_vendor_registration_creates_user_application_and_history_without_vendor(self):
        client = APIClient()
        payload = {
            "email": "NewSeller@Example.COM",
            "password": "StrongPassword!2026",
            "full_name": "Meera Nair",
            "phone_number": "+919800011122",
            **_valid_business_payload(store_name="Malabar Crafts", desired_slug="malabar-crafts"),
        }
        res = client.post(reverse("vendor-register"), payload, format="json")
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertEqual(body["user"]["email"], "newseller@example.com")
        self.assertFalse(body["user"]["is_email_verified"])
        self.assertEqual(body["application"]["status"], ApplicationStatus.DRAFT)
        self.assertEqual(body["application"]["store_name"], "Malabar Crafts")

        user = User.objects.get(email="newseller@example.com")
        self.assertTrue(CustomerProfile.objects.filter(user=user).exists())
        self.assertTrue(user.user_roles.filter(role__code="registered_customer").exists())
        app = VendorApplication.objects.get(applicant=user)
        self.assertEqual(app.status, ApplicationStatus.DRAFT)
        self.assertEqual(
            VendorApplicationHistory.objects.filter(application=app, action="created").count(),
            1,
        )
        # Never auto-creates an approved Vendor or VendorMembership
        self.assertEqual(Vendor.objects.count(), 0)
        self.assertEqual(VendorMembership.objects.count(), 0)

        # User signs in with session auth, gets customer portal only, and is denied vendor APIs
        login_res = client.post(
            reverse("auth-login"),
            {"email": "newseller@example.com", "password": "StrongPassword!2026"},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)
        portals_res = client.get(reverse("portal-list"))
        self.assertEqual(portals_res.status_code, 200)
        portal_types = [p["portal"] for p in portals_res.json()["portals"]]
        self.assertEqual(portal_types, ["customer"])

        denied_vendor = client.get(reverse("vendor-profile"))
        self.assertEqual(denied_vendor.status_code, 403)

    def test_vendor_registration_rollback_and_duplicate_checks(self):
        client = APIClient()
        initial_users = User.objects.count()

        # Invalid/incomplete vendor application leaves zero User/CustomerProfile/Application rows
        bad_res = client.post(
            reverse("vendor-register"),
            {
                "email": "incomplete@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Incomplete Seller",
                "store_name": "Only Store",
            },
            format="json",
        )
        self.assertEqual(bad_res.status_code, 400)
        self.assertEqual(User.objects.count(), initial_users)
        self.assertEqual(VendorApplication.objects.count(), 0)

        # Simulated failure inside application creation rolls back the outer User write too
        with patch(
            "apps.vendors.services.create_vendor_application",
            side_effect=RuntimeError("simulated db error"),
        ):
            with self.assertRaises(RuntimeError):
                client.post(
                    reverse("vendor-register"),
                    {
                        "email": "rollback@example.com",
                        "password": "StrongPassword!2026",
                        "full_name": "Rollback Seller",
                        **_valid_business_payload(),
                    },
                    format="json",
                )
        self.assertFalse(User.objects.filter(email="rollback@example.com").exists())
        self.assertEqual(User.objects.count(), initial_users)

        # Successful registration followed by case-insensitive duplicate email is rejected
        ok_res = client.post(
            reverse("vendor-register"),
            {
                "email": "seller.dup@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Dup Seller",
                **_valid_business_payload(store_name="Dup Store", desired_slug="dup-store"),
            },
            format="json",
        )
        self.assertEqual(ok_res.status_code, 201)

        dup_res = client.post(
            reverse("vendor-register"),
            {
                "email": "SELLER.DUP@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Dup Seller 2",
                **_valid_business_payload(store_name="Dup Store 2", desired_slug="dup-store-2"),
            },
            format="json",
        )
        self.assertEqual(dup_res.status_code, 400)
        self.assertEqual(dup_res.json()["error"]["code"], "email_already_exists")

        # Duplicate active application by same user rejected with 409 Conflict
        client.force_authenticate(user=User.objects.get(email="seller.dup@example.com"))
        dup_app = client.post(
            self.list_create_url,
            _valid_business_payload(store_name="Second Draft"),
            format="json",
        )
        self.assertEqual(dup_app.status_code, 409)
        self.assertEqual(dup_app.json()["error"]["code"], "active_application_exists")

    def test_full_vendor_onboarding_super_admin_visibility_and_r08_isolation(self):
        seller_client = APIClient()
        reg_res = seller_client.post(
            reverse("vendor-register"),
            {
                "email": "e2evendor@example.com",
                "password": "StrongPassword!2026",
                "full_name": "E2E Vendor",
                **_valid_business_payload(store_name="E2E Store", desired_slug="e2e-store"),
            },
            format="json",
        )
        self.assertEqual(reg_res.status_code, 201)
        app_uuid = reg_res.json()["application"]["public_id"]

        seller_user = User.objects.get(email="e2evendor@example.com")
        seller_user.is_email_verified = True
        seller_user.save(update_fields=["is_email_verified"])
        seller_client.post(
            reverse("auth-login"),
            {"email": "e2evendor@example.com", "password": "StrongPassword!2026"},
            format="json",
        )
        submit_res = seller_client.post(
            reverse("vendor-application-submit", kwargs={"application_uuid": app_uuid})
        )
        self.assertEqual(submit_res.status_code, 200)
        self.assertEqual(submit_res.json()["status"], ApplicationStatus.SUBMITTED)

        # Super Admin sees submitted application + history, and ZERO Vendor rows prior to approval
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.ops_admin)
        admin_apps = admin_client.get(
            reverse("admin-vendor-application-list"), {"status": ApplicationStatus.SUBMITTED}
        )
        self.assertEqual(admin_apps.status_code, 200)
        matched = [a for a in admin_apps.json()["results"] if a["public_id"] == app_uuid]
        self.assertEqual(len(matched), 1)
        self.assertGreaterEqual(len(matched[0]["history"]), 2)
        self.assertEqual(admin_client.get(reverse("admin-vendor-list")).json()["results"], [])

        # Approve -> creates Vendor + VendorMembership; portal unlocks and Super Admin lists it
        approve_res = admin_client.post(
            reverse("admin-vendor-application-approve", kwargs={"application_uuid": app_uuid}),
            {"review_notes": "Approved for E2E test"},
            format="json",
        )
        self.assertEqual(approve_res.status_code, 200)
        vendor_uuid = approve_res.json()["approved_vendor"]["public_id"]

        portals = seller_client.get(reverse("portal-list")).json()["portals"]
        vendor_portal = next((p for p in portals if p["portal"] == "vendor"), None)
        self.assertIsNotNone(vendor_portal)
        self.assertEqual(vendor_portal["vendors"][0]["public_id"], vendor_uuid)

        admin_vendors = admin_client.get(reverse("admin-vendor-list")).json()["results"]
        self.assertTrue(any(v["public_id"] == vendor_uuid for v in admin_vendors))

        # R-08 vendor access succeeds for own vendor_uuid, blocks foreign X-Vendor-ID
        other_vendor = Vendor.objects.create(
            name="Other Vendor", slug="other-vendor-r08", status=VendorStatus.APPROVED
        )
        ok_profile = seller_client.get(
            reverse("vendor-r08-profile", kwargs={"vendor_uuid": vendor_uuid}),
            HTTP_X_VENDOR_ID=vendor_uuid,
        )
        self.assertEqual(ok_profile.status_code, 200)
        cross_profile = seller_client.get(
            reverse("vendor-r08-profile", kwargs={"vendor_uuid": other_vendor.public_id}),
            HTTP_X_VENDOR_ID=str(other_vendor.public_id),
        )
        self.assertEqual(cross_profile.status_code, 403)
        header_mismatch = seller_client.get(
            reverse("vendor-r08-profile", kwargs={"vendor_uuid": vendor_uuid}),
            HTTP_X_VENDOR_ID=str(other_vendor.public_id),
        )
        self.assertEqual(header_mismatch.status_code, 403)

    def test_recover_approved_application_missing_vendor_provisioning(self):
        app_client = APIClient()
        app_client.force_authenticate(user=self.applicant)
        app_uuid = app_client.post(
            self.list_create_url,
            _valid_business_payload(store_name="Recover Store", desired_slug="recover-store"),
            format="json",
        ).json()["public_id"]

        # Simulate legacy/direct-DB corruption where status='approved' without Vendor or Membership
        VendorApplication.objects.filter(public_id=app_uuid).update(
            status=ApplicationStatus.APPROVED
        )
        self.assertEqual(Vendor.objects.count(), 0)
        self.assertEqual(VendorMembership.objects.count(), 0)

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.ops_admin)
        approve_url = reverse(
            "admin-vendor-application-approve", kwargs={"application_uuid": app_uuid}
        )
        recovered = admin_client.post(
            approve_url, {"review_notes": "Recovered missing provisioning"}, format="json"
        )
        self.assertEqual(recovered.status_code, 200)
        vendor_uuid = recovered.json()["approved_vendor"]["public_id"]

        self.assertEqual(Vendor.objects.count(), 1)
        self.assertEqual(VendorMembership.objects.filter(user=self.applicant).count(), 1)
        self.assertEqual(
            VendorApplicationHistory.objects.filter(
                application__public_id=app_uuid, action="approved"
            ).count(),
            1,
        )

        # Idempotent retry creates no duplicates
        retry = admin_client.post(approve_url, {}, format="json")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(Vendor.objects.count(), 1)
        self.assertEqual(VendorMembership.objects.filter(user=self.applicant).count(), 1)

        # Portal discovery & R-08 vendor profile now succeed
        portals = app_client.get(reverse("portal-list")).json()["portals"]
        vp = next((p for p in portals if p["portal"] == "vendor"), None)
        self.assertIsNotNone(vp)
        self.assertEqual(vp["vendors"][0]["public_id"], vendor_uuid)
        self.assertEqual(
            app_client.get(
                reverse("vendor-r08-profile", kwargs={"vendor_uuid": vendor_uuid}),
                HTTP_X_VENDOR_ID=vendor_uuid,
            ).status_code,
            200,
        )
