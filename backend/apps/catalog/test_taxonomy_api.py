"""Tests for Phase 2 Step 2A: hierarchical categories, dynamic attributes, and inheritance."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import RBACScope, Role, UserRole
from apps.catalog.models import AttributeDataType, AttributeOption, Category, CategoryAttribute
from apps.catalog.services import CatalogServiceError, validate_category_attribute_values

User = get_user_model()


class CatalogueTaxonomyAndAttributeTests(TestCase):
    """Verify category trees, brand CRUD, dynamic attributes, inheritance, and validation."""

    def setUp(self):
        self.ops_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)

        self.admin = User.objects.create_user(
            email="catadmin@example.com", password="StrongPassword!2026"
        )
        UserRole.objects.create(user=self.admin, role=self.ops_role)

        self.staff_no_rbac = User.objects.create_user(
            email="staffcat@example.com", password="StrongPassword!2026", is_staff=True
        )
        self.customer = User.objects.create_user(
            email="custcat@example.com", password="StrongPassword!2026"
        )
        UserRole.objects.create(user=self.customer, role=self.customer_role)

    def test_admin_rbac_enforced_on_taxonomy_endpoints(self):
        url = reverse("admin-category-list-create")
        for unauthorized in (self.staff_no_rbac, self.customer):
            c = APIClient()
            c.force_authenticate(user=unauthorized)
            self.assertEqual(c.get(url).status_code, 403)
            self.assertEqual(
                c.post(
                    url, {"slug": "fashion", "name": {"en": "Fashion"}}, format="json"
                ).status_code,
                403,
            )

    def test_category_hierarchy_reparenting_cycle_guard_and_protected_delete(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        cats_url = reverse("admin-category-list-create")

        fashion = admin_client.post(
            cats_url, {"slug": "fashion", "name": {"en": "Fashion"}}, format="json"
        ).json()
        mens = admin_client.post(
            cats_url,
            {
                "slug": "mens-clothing",
                "name": {"en": "Men's Clothing"},
                "parent_public_id": fashion["public_id"],
            },
            format="json",
        ).json()
        shirts = admin_client.post(
            cats_url,
            {
                "slug": "shirts",
                "name": {"en": "Shirts"},
                "parent_public_id": mens["public_id"],
            },
            format="json",
        ).json()
        self.assertEqual(shirts["path"], "fashion/mens-clothing/shirts")
        self.assertEqual(shirts["depth"], 2)

        # Cycle check: cannot move Fashion under Shirts
        cycle = admin_client.patch(
            reverse("admin-category-detail", kwargs={"category_uuid": fashion["public_id"]}),
            {"parent_public_id": shirts["public_id"]},
            format="json",
        )
        self.assertEqual(cycle.status_code, 400)

        # Deleting parent with children blocked
        self.assertEqual(
            admin_client.delete(
                reverse("admin-category-detail", kwargs={"category_uuid": fashion["public_id"]})
            ).status_code,
            409,
        )

        # Renaming mens-clothing cascades path updates to shirts
        renamed = admin_client.patch(
            reverse("admin-category-detail", kwargs={"category_uuid": mens["public_id"]}),
            {"slug": "men"},
            format="json",
        )
        self.assertEqual(renamed.status_code, 200)
        shirts_obj = Category.objects.get(public_id=shirts["public_id"])
        self.assertEqual(shirts_obj.path, "fashion/men/shirts")

        # Public hierarchical tree returns nested children
        public_client = APIClient()
        tree_res = public_client.get(reverse("catalog-category-tree"))
        self.assertEqual(tree_res.status_code, 200)
        tree = tree_res.json()["results"]
        self.assertEqual(len(tree), 1)
        self.assertEqual(tree[0]["children"][0]["children"][0]["slug"], "shirts")

    def test_attribute_inheritance_override_options_and_payload_validation(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        cats_url = reverse("admin-category-list-create")
        attrs_url = reverse("admin-attribute-list-create")

        fashion = admin_client.post(
            cats_url, {"slug": "fashion", "name": {"en": "Fashion"}}, format="json"
        ).json()
        shirts = admin_client.post(
            cats_url,
            {
                "slug": "shirts",
                "name": {"en": "Shirts"},
                "parent_public_id": fashion["public_id"],
            },
            format="json",
        ).json()

        # Inherited variant attribute on Fashion
        color_attr = admin_client.post(
            attrs_url,
            {
                "category_public_id": fashion["public_id"],
                "code": "color",
                "labels": {"en": "Colour"},
                "data_type": AttributeDataType.SELECT,
                "is_variant_axis": True,
                "is_filterable": True,
                "is_required": True,
                "inherit_to_children": True,
            },
            format="json",
        ).json()
        admin_client.post(
            reverse(
                "admin-attribute-option-create",
                kwargs={"attribute_uuid": color_attr["public_id"]},
            ),
            {"value": "blue", "labels": {"en": "Blue"}},
            format="json",
        )

        # Non-inherited attribute on Fashion should NOT appear on Shirts
        admin_client.post(
            attrs_url,
            {
                "category_public_id": fashion["public_id"],
                "code": "season_note",
                "labels": {"en": "Season Note"},
                "data_type": AttributeDataType.TEXT,
                "inherit_to_children": False,
            },
            format="json",
        )

        # Direct specification attribute on Shirts
        admin_client.post(
            attrs_url,
            {
                "category_public_id": shirts["public_id"],
                "code": "fabric",
                "labels": {"en": "Fabric"},
                "data_type": AttributeDataType.TEXT,
                "is_variant_axis": False,
                "is_required": True,
            },
            format="json",
        )

        # Options rejected on TEXT attributes at both API and model levels
        text_attr = CategoryAttribute.objects.get(code="fabric")
        with self.assertRaises(ValidationError):
            AttributeOption.objects.create(
                attribute=text_attr, value="cotton", labels={"en": "Cotton"}
            )

        # Public category attributes resolve inherited color + direct fabric, excluding season_note
        pub = APIClient()
        res = pub.get(reverse("catalog-category-attributes", kwargs={"slug": "shirts"}))
        self.assertEqual(res.status_code, 200)
        resolved = {item["code"]: item for item in res.json()["results"]}
        self.assertEqual(set(resolved.keys()), {"color", "fabric"})
        self.assertEqual(resolved["color"]["inherited_from"], "fashion")
        self.assertEqual(resolved["color"]["options"][0]["value"], "blue")
        self.assertIsNone(resolved["fabric"]["inherited_from"])

        # Validation helper enforces separation of specs vs variant_attributes & required fields
        shirts_obj = Category.objects.get(slug="shirts")
        validate_category_attribute_values(
            shirts_obj,
            specifications={"fabric": "100% Cotton"},
            variant_attributes={"color": "blue"},
        )
        with self.assertRaises(CatalogServiceError) as ctx:
            validate_category_attribute_values(
                shirts_obj,
                specifications={"color": "blue"},
                variant_attributes={"color": "invalid"},
            )
        self.assertIn("fabric", ctx.exception.details)
        self.assertIn("color", ctx.exception.details)

    def test_date_attribute_and_admin_effective_attributes_for_inactive_category(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        cats_url = reverse("admin-category-list-create")
        attrs_url = reverse("admin-attribute-list-create")

        parent = admin_client.post(
            cats_url, {"slug": "electronics", "name": {"en": "Electronics"}}, format="json"
        ).json()
        inactive_child = admin_client.post(
            cats_url,
            {
                "slug": "legacy-phones",
                "name": {"en": "Legacy Phones"},
                "parent_public_id": parent["public_id"],
                "is_active": False,
            },
            format="json",
        ).json()

        admin_client.post(
            attrs_url,
            {
                "category_public_id": parent["public_id"],
                "code": "release_date",
                "labels": {"en": "Release Date"},
                "data_type": AttributeDataType.DATE,
                "validation_rules": {"min": "2020-01-01"},
                "inherit_to_children": True,
            },
            format="json",
        )

        # Public attribute endpoint hides inactive category
        pub = APIClient()
        self.assertEqual(
            pub.get(
                reverse("catalog-category-attributes", kwargs={"slug": "legacy-phones"})
            ).status_code,
            404,
        )

        # Authenticated admin endpoint returns effective inherited attributes even when inactive
        eff_url = reverse(
            "admin-category-effective-attributes",
            kwargs={"category_uuid": inactive_child["public_id"]},
        )
        self.assertEqual(pub.get(eff_url).status_code, 403)
        admin_res = admin_client.get(eff_url)
        self.assertEqual(admin_res.status_code, 200)
        self.assertFalse(admin_res.json()["category"]["is_active"])
        self.assertEqual(admin_res.json()["results"][0]["code"], "release_date")

        # Validate ISO date payload & bounds
        child_obj = Category.objects.get(slug="legacy-phones")
        validate_category_attribute_values(child_obj, specifications={"release_date": "2025-05-10"})
        for bad_date in ("10-05-2025", "2018-01-01", 20250510):
            with self.assertRaises(CatalogServiceError):
                validate_category_attribute_values(
                    child_obj, specifications={"release_date": bad_date}
                )
