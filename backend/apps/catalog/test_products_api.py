"""Tests for Phase 2 Step 2B: canonical Product, ProductVariant, ProductMedia, and Moderation."""

import io
import json
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import CustomerProfile, RBACScope, Role, UserRole
from apps.catalog.models import (
    AttributeDataType,
    AttributeOption,
    Brand,
    CatalogModerationLog,
    Category,
    CategoryAttribute,
    ModerationStatus,
    Product,
    ProductMedia,
    ProductVariant,
)
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus

User = get_user_model()


def _make_png_image(name="product.png", color=(40, 90, 200)):
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=color).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


class CanonicalProductManagementTests(TestCase):
    """Verify Product, ProductVariant, ProductMedia, vendor proposals, moderation & RBAC."""

    def setUp(self):
        self.temp_media_dir = tempfile.mkdtemp(prefix="clickbuy_test_media_")
        self.storages_override = override_settings(
            STORAGES={
                "default": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                    "OPTIONS": {"location": self.temp_media_dir, "base_url": "/media/"},
                },
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
                "private": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                    "OPTIONS": {"location": self.temp_media_dir, "base_url": None},
                },
            }
        )
        self.storages_override.enable()

        self.ops_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)
        self.finance_role = Role.objects.get(code="finance_administrator", scope=RBACScope.PLATFORM)
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)
        self.vendor_owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)
        self.inv_mgr_role = Role.objects.get(code="inventory_manager", scope=RBACScope.VENDOR)

        self.admin = User.objects.create_user(
            email="catmod@example.com", password="StrongPassword!2026"
        )
        UserRole.objects.create(user=self.admin, role=self.ops_role)

        self.finance_admin = User.objects.create_user(
            email="finmod@example.com", password="StrongPassword!2026", is_staff=True
        )
        UserRole.objects.create(user=self.finance_admin, role=self.finance_role)

        self.vendor_a_user = User.objects.create_user(
            email="vendora@example.com", password="StrongPassword!2026"
        )
        CustomerProfile.objects.create(user=self.vendor_a_user)
        UserRole.objects.create(user=self.vendor_a_user, role=self.customer_role)

        self.vendor_b_user = User.objects.create_user(
            email="vendorb@example.com", password="StrongPassword!2026"
        )
        self.vendor_inv_user = User.objects.create_user(
            email="invonly@example.com", password="StrongPassword!2026"
        )

        self.vendor_a = Vendor.objects.create(
            name="Alpha Apparel", slug="alpha-apparel", status=VendorStatus.APPROVED
        )
        self.vendor_b = Vendor.objects.create(
            name="Beta Retail", slug="beta-retail", status=VendorStatus.APPROVED
        )
        VendorMembership.objects.create(
            user=self.vendor_a_user,
            vendor=self.vendor_a,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )
        VendorMembership.objects.create(
            user=self.vendor_b_user,
            vendor=self.vendor_b,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )
        VendorMembership.objects.create(
            user=self.vendor_inv_user,
            vendor=self.vendor_a,
            role=self.inv_mgr_role,
            status=MembershipStatus.ACTIVE,
        )

        # Taxonomy setup
        self.category = Category.objects.create(
            slug="shirts", path="shirts", depth=0, name={"en": "Shirts"}, is_active=True
        )
        self.brand = Brand.objects.create(slug="deccan-loom", name={"en": "Deccan Loom"})
        self.fabric_attr = CategoryAttribute.objects.create(
            category=self.category,
            code="fabric",
            labels={"en": "Fabric"},
            data_type=AttributeDataType.TEXT,
            is_required=True,
            is_variant_axis=False,
        )
        self.color_attr = CategoryAttribute.objects.create(
            category=self.category,
            code="color",
            labels={"en": "Colour"},
            data_type=AttributeDataType.SELECT,
            is_required=True,
            is_variant_axis=True,
        )
        AttributeOption.objects.create(
            attribute=self.color_attr, value="blue", labels={"en": "Blue"}
        )
        AttributeOption.objects.create(
            attribute=self.color_attr, value="black", labels={"en": "Black"}
        )

    def tearDown(self):
        self.storages_override.disable()
        shutil.rmtree(self.temp_media_dir, ignore_errors=True)

    def test_admin_product_variants_media_and_public_visibility(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        admin_products_url = reverse("admin-product-list-create")

        # Invalid specifications rejected
        bad = admin_client.post(
            admin_products_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "bad-shirt",
                "title": {"en": "Bad Shirt"},
                "specifications": {"color": "blue"},  # variant axis in specs + missing fabric
                "publish": True,
            },
            format="json",
        )
        self.assertEqual(bad.status_code, 400)

        # Create published canonical product with default variant
        created = admin_client.post(
            admin_products_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "classic-linen-shirt",
                "title": {"en": "Classic Linen Shirt"},
                "short_description": {"en": "Breathable summer shirt"},
                "specifications": {"fabric": "100% Linen"},
                "gtin": "8901234567890",
                "default_variant_attributes": {"color": "blue"},
                "publish": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        prod_data = created.json()
        prod_uuid = prod_data["public_id"]
        self.assertEqual(prod_data["moderation_status"], ModerationStatus.APPROVED)
        self.assertEqual(len(prod_data["variants"]), 1)
        self.assertTrue(prod_data["variants"][0]["is_default"])

        # Duplicate variant combination prevented
        var_url = reverse("admin-product-variant-create", kwargs={"product_uuid": prod_uuid})
        dup_var = admin_client.post(
            var_url, {"variant_attributes": {"color": "blue"}}, format="json"
        )
        self.assertEqual(dup_var.status_code, 409)

        # Add second variant and make it default cleanly
        v2 = admin_client.post(
            var_url,
            {
                "sku_code": "classic-linen-black",
                "title_suffix": {"en": "Black"},
                "variant_attributes": {"color": "black"},
                "is_default": True,
            },
            format="json",
        )
        self.assertEqual(v2.status_code, 201)
        self.assertTrue(v2.json()["is_default"])
        self.assertEqual(
            ProductVariant.objects.filter(product__public_id=prod_uuid, is_default=True).count(),
            1,
        )

        # Media upload validation + primary swapping + temp media isolation
        media_url = reverse("admin-product-media-create", kwargs={"product_uuid": prod_uuid})
        bad_img = admin_client.post(
            media_url,
            {"image": SimpleUploadedFile("bad.exe", b"MZ", content_type="image/png")},
            format="multipart",
        )
        self.assertEqual(bad_img.status_code, 400)

        m1 = admin_client.post(
            media_url,
            {
                "image": _make_png_image("front.png"),
                "alt_text": json.dumps({"en": "Front"}),
                "display_order": 1,
            },
            format="multipart",
        )
        self.assertEqual(m1.status_code, 201, m1.data)
        self.assertTrue(m1.json()["is_primary"])
        m1_obj = ProductMedia.objects.get(public_id=m1.json()["public_id"])
        self.assertTrue(
            os.path.abspath(m1_obj.image.path).startswith(
                os.path.abspath(self.temp_media_dir) + os.sep
            )
        )

        m2 = admin_client.post(
            media_url,
            {"image": _make_png_image("side.png"), "is_primary": True, "display_order": 0},
            format="multipart",
        )
        self.assertEqual(m2.status_code, 201)
        m1_obj.refresh_from_db()
        self.assertFalse(m1_obj.is_primary)

        # Public retrieval exposes approved product + specs + variants + media
        pub = APIClient()
        pub_list = pub.get(reverse("catalog-product-list"))
        self.assertEqual(pub_list.status_code, 200)
        self.assertEqual(pub_list.json()["count"], 1)

        pub_detail = pub.get(
            reverse("catalog-product-detail", kwargs={"slug": "classic-linen-shirt"})
        )
        self.assertEqual(pub_detail.status_code, 200)
        self.assertEqual(pub_detail.json()["specifications"]["fabric"], "100% Linen")
        self.assertEqual(len(pub_detail.json()["variants"]), 2)

    def test_vendor_proposal_moderation_lifecycle_isolation_and_multi_tab_url_scope(self):
        vendor_client = APIClient()
        vendor_client.force_authenticate(user=self.vendor_a_user)

        # Simulate Tab B setting global PORTAL_SESSION_KEY to "customer" (R-08 regression check)
        vendor_client.post(reverse("portal-select"), {"portal": "customer"}, format="json")

        prop_list_url = reverse(
            "vendor-product-proposal-list-create",
            kwargs={"vendor_uuid": self.vendor_a.public_id},
        )

        # Vendor cannot directly publish (publish=True ignored -> stays DRAFT)
        create_res = vendor_client.post(
            prop_list_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "handloom-kurta-shirt",
                "title": {"en": "Handloom Kurta Shirt"},
                "default_variant_attributes": {"color": "blue"},
                "publish": True,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, 201, create_res.data)
        prop_uuid = create_res.json()["public_id"]
        self.assertEqual(create_res.json()["moderation_status"], ModerationStatus.DRAFT)

        # Unapproved proposal is invisible on public discovery endpoints
        pub = APIClient()
        self.assertEqual(pub.get(reverse("catalog-product-list")).json()["count"], 0)
        self.assertEqual(
            pub.get(
                reverse("catalog-product-detail", kwargs={"slug": "handloom-kurta-shirt"})
            ).status_code,
            404,
        )

        # Vendor B & Inventory Manager cannot access or submit Vendor A's proposal
        other_vendor_client = APIClient()
        other_vendor_client.force_authenticate(user=self.vendor_b_user)
        self.assertEqual(
            other_vendor_client.get(
                reverse(
                    "vendor-product-proposal-detail",
                    kwargs={"vendor_uuid": self.vendor_b.public_id, "product_uuid": prop_uuid},
                )
            ).status_code,
            404,
        )
        self.assertEqual(
            other_vendor_client.get(
                reverse(
                    "vendor-product-proposal-detail",
                    kwargs={"vendor_uuid": self.vendor_a.public_id, "product_uuid": prop_uuid},
                )
            ).status_code,
            403,
        )
        inv_client = APIClient()
        inv_client.force_authenticate(user=self.vendor_inv_user)
        self.assertEqual(inv_client.get(prop_list_url).status_code, 403)

        # Submitting without required "fabric" spec fails cleanly
        submit_url = reverse(
            "vendor-product-proposal-submit",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "product_uuid": prop_uuid},
        )
        self.assertEqual(vendor_client.post(submit_url).status_code, 400)

        # Complete spec and submit
        detail_url = reverse(
            "vendor-product-proposal-detail",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "product_uuid": prop_uuid},
        )
        patch_res = vendor_client.patch(
            detail_url, {"specifications": {"fabric": "Handspun Cotton"}}, format="json"
        )
        self.assertEqual(patch_res.status_code, 200)
        sub_res = vendor_client.post(submit_url)
        self.assertEqual(sub_res.status_code, 200)
        self.assertEqual(sub_res.json()["moderation_status"], ModerationStatus.PENDING_REVIEW)

        # Locked while pending review
        self.assertEqual(
            vendor_client.patch(
                detail_url, {"specifications": {"fabric": "Silk"}}, format="json"
            ).status_code,
            400,
        )

        # Staff without platform.catalog.moderate (finance_admin) cannot moderate
        fin_client = APIClient()
        fin_client.force_authenticate(user=self.finance_admin)
        mod_url = reverse("admin-product-moderate", kwargs={"product_uuid": prop_uuid})
        self.assertEqual(
            fin_client.post(mod_url, {"action": "approve"}, format="json").status_code, 403
        )

        # Authorized ops admin requests changes, vendor resubmits, admin approves
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        self.assertEqual(
            admin_client.post(
                mod_url, {"action": "request_changes", "reason": "Add model note"}, format="json"
            ).status_code,
            200,
        )
        self.assertEqual(
            vendor_client.patch(
                detail_url, {"short_description": {"en": "Artisan kurta shirt"}}, format="json"
            ).status_code,
            200,
        )
        vendor_client.post(submit_url)

        approved = admin_client.post(
            mod_url, {"action": "approve", "notes": "Verified catalog entry"}, format="json"
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["moderation_status"], ModerationStatus.APPROVED)
        self.assertEqual(pub.get(reverse("catalog-product-list")).json()["count"], 1)

        # Moderation logs are immutable
        first_log = CatalogModerationLog.objects.first()
        first_log.reason = "tampered"
        with self.assertRaises(ValidationError):
            first_log.save()

    def test_duplicate_proposal_prevention_and_admin_merge(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        canonical = admin_client.post(
            reverse("admin-product-list-create"),
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "oxford-cotton-shirt",
                "title": {"en": "Oxford Cotton Shirt"},
                "specifications": {"fabric": "Oxford Cotton"},
                "gtin": "8909998887776",
                "default_variant_attributes": {"color": "blue"},
                "publish": True,
            },
            format="json",
        ).json()

        vendor_client = APIClient()
        vendor_client.force_authenticate(user=self.vendor_a_user)
        prop_url = reverse(
            "vendor-product-proposal-list-create",
            kwargs={"vendor_uuid": self.vendor_a.public_id},
        )

        # Duplicate GTIN or normalized title blocked at proposal creation (409)
        dup_gtin = vendor_client.post(
            prop_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "dup-oxford",
                "title": {"en": "Different Name"},
                "gtin": "8909998887776",
                "default_variant_attributes": {"color": "blue"},
            },
            format="json",
        )
        self.assertEqual(dup_gtin.status_code, 409)

        dup_title = vendor_client.post(
            prop_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "dup-oxford-title",
                "title": {"en": "  oxford   cotton shirt  "},
                "default_variant_attributes": {"color": "blue"},
            },
            format="json",
        )
        self.assertEqual(dup_title.status_code, 409)

        # Near-duplicate proposal created with slight variant title, then admin merges
        near_dup = vendor_client.post(
            prop_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "oxford-shirt-edition",
                "title": {"en": "Oxford Cotton Shirt Classic Edition"},
                "specifications": {"fabric": "Oxford Cotton"},
                "default_variant_attributes": {"color": "blue"},
            },
            format="json",
        ).json()

        merged = admin_client.post(
            reverse("admin-product-moderate", kwargs={"product_uuid": near_dup["public_id"]}),
            {
                "action": "merge",
                "target_product_public_id": canonical["public_id"],
                "reason": "Duplicate of Oxford Cotton Shirt",
            },
            format="json",
        )
        self.assertEqual(merged.status_code, 200)
        self.assertEqual(merged.json()["merged_into_public_id"], canonical["public_id"])
        self.assertEqual(merged.json()["moderation_status"], ModerationStatus.REJECTED)
        self.assertFalse(Product.objects.get(public_id=near_dup["public_id"]).is_active)

    def test_vendor_proposal_variant_media_crud_and_changes_requested_response(self):
        vendor_client = APIClient()
        vendor_client.force_authenticate(user=self.vendor_a_user)
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)

        prop_url = reverse(
            "vendor-product-proposal-list-create",
            kwargs={"vendor_uuid": self.vendor_a.public_id},
        )
        prop = vendor_client.post(
            prop_url,
            {
                "category_public_id": str(self.category.public_id),
                "brand_public_id": str(self.brand.public_id),
                "slug": "linen-kurta",
                "title": {"en": "Linen Kurta"},
                "specifications": {"fabric": "Linen"},
                "default_variant_attributes": {"color": "black"},
            },
            format="json",
        ).json()
        p_uuid = prop["public_id"]

        # Add second variant, update it, and upload + update + delete media.
        var_res = vendor_client.post(
            reverse(
                "vendor-product-proposal-variant-create",
                kwargs={"vendor_uuid": self.vendor_a.public_id, "product_uuid": p_uuid},
            ),
            {"variant_attributes": {"color": "blue"}},
            format="json",
        )
        self.assertEqual(var_res.status_code, 201)
        var_uuid = var_res.json()["public_id"]
        self.assertEqual(
            vendor_client.patch(
                reverse(
                    "vendor-product-proposal-variant-detail",
                    kwargs={
                        "vendor_uuid": self.vendor_a.public_id,
                        "product_uuid": p_uuid,
                        "variant_uuid": var_uuid,
                    },
                ),
                {"mpn": "LK-BLUE-01"},
                format="json",
            ).json()["mpn"],
            "LK-BLUE-01",
        )

        from django.core.files.uploadedfile import SimpleUploadedFile

        # 1x1 PNG bytes
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
            b"\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        media_upload_url = reverse(
            "vendor-product-proposal-media-upload",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "product_uuid": p_uuid},
        )
        up_res = vendor_client.post(
            media_upload_url,
            {"image": SimpleUploadedFile("kurta.png", png_bytes, content_type="image/png")},
            format="multipart",
        )
        self.assertEqual(up_res.status_code, 201)
        m_uuid = up_res.json()["public_id"]
        media_detail_url = reverse(
            "vendor-product-proposal-media-detail",
            kwargs={
                "vendor_uuid": self.vendor_a.public_id,
                "product_uuid": p_uuid,
                "media_uuid": m_uuid,
            },
        )
        self.assertEqual(
            vendor_client.patch(
                media_detail_url, {"alt_text": {"en": "Front view"}}, format="json"
            ).json()["alt_text"],
            {"en": "Front view"},
        )

        # Cross-vendor isolation on proposal media detail.
        vb_client = APIClient()
        vb_client.force_authenticate(user=self.vendor_b_user)
        self.assertEqual(
            vb_client.get(
                reverse(
                    "vendor-product-proposal-media-detail",
                    kwargs={
                        "vendor_uuid": self.vendor_b.public_id,
                        "product_uuid": p_uuid,
                        "media_uuid": m_uuid,
                    },
                )
            ).status_code,
            404,
        )

        # Submit -> admin requests changes -> vendor edits & resubmits with response_note.
        sub_url = reverse(
            "vendor-product-proposal-submit",
            kwargs={"vendor_uuid": self.vendor_a.public_id, "product_uuid": p_uuid},
        )
        self.assertEqual(vendor_client.post(sub_url).status_code, 200)
        self.assertEqual(
            admin_client.post(
                reverse("admin-product-moderate", kwargs={"product_uuid": p_uuid}),
                {"action": "request_changes", "reason": "Clarify linen grade"},
                format="json",
            ).status_code,
            200,
        )
        resub = vendor_client.post(
            sub_url,
            {"response_note": "Updated linen specification and verified media"},
            format="json",
        )
        self.assertEqual(resub.status_code, 200)
        self.assertEqual(resub.json()["moderation_status"], ModerationStatus.PENDING_REVIEW)
        self.assertEqual(
            resub.json()["moderation_logs"][-1]["reason"],
            "Updated linen specification and verified media",
        )
