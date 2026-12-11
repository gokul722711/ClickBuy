"""Focused model, constraint, RBAC, and admin form tests for apps.accounts."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.forms import ClickBuyUserCreationForm
from apps.accounts.models import CustomerProfile, Permission, RBACScope, Role, UserRole

User = get_user_model()


class UserModelTests(TestCase):
    """Verify email-primary User model, manager, and case-insensitive uniqueness."""

    def test_create_user_normalizes_email_and_has_no_username_field(self):
        self.assertFalse(any(f.name == "username" for f in User._meta.fields))

        user = User.objects.create_user(
            email="  Alice.Smith@Example.COM ",
            password="StrongPass!123",
            full_name="Alice Smith",
        )
        self.assertEqual(user.email, "alice.smith@example.com")
        self.assertTrue(user.check_password("StrongPass!123"))
        self.assertIsNotNone(user.public_id)
        self.assertIsInstance(user.id, int)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_email_verified)

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email="   ", password="StrongPass!123")

    def test_create_superuser_sets_required_flags(self):
        admin_user = User.objects.create_superuser(
            email="Admin@ClickBuy.IN",
            password="SuperSecret!123",
        )
        self.assertEqual(admin_user.email, "admin@clickbuy.in")
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)
        self.assertTrue(admin_user.is_active)

    def test_create_superuser_requires_password_and_flags(self):
        with self.assertRaises(ValueError):
            User.objects.create_superuser(email="admin@clickbuy.in", password=None)
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@clickbuy.in",
                password="StrongPass!123",
                is_staff=False,
            )

    def test_case_insensitive_email_uniqueness_enforced_by_database(self):
        User.objects.create_user(email="buyer@example.com", password="StrongPass!123")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                # Bypass model.save normalization via bulk_create to test DB functional constraint
                User.objects.bulk_create([User(email="BUYER@example.com", password="x")])


class CustomerProfileAndRBACTests(TestCase):
    """Verify CustomerProfile, seeded RBAC roles/permissions, and UserRole constraints."""

    def test_initial_system_roles_and_permissions_are_seeded(self):
        expected_roles = {
            "super_administrator",
            "operations_administrator",
            "finance_administrator",
            "support_administrator",
            "vendor_owner",
            "store_manager",
            "product_manager",
            "inventory_manager",
            "order_manager",
            "finance_staff",
            "registered_customer",
        }
        seeded_codes = set(Role.objects.filter(is_system=True).values_list("code", flat=True))
        self.assertTrue(expected_roles.issubset(seeded_codes))
        self.assertGreaterEqual(Permission.objects.count(), 20)

        owner_role = Role.objects.get(code="vendor_owner")
        self.assertEqual(owner_role.get_localized_name("hi"), "Vendor Owner")

    def test_customer_profile_and_user_role_constraints(self):
        user = User.objects.create_user(email="customer@example.com", password="StrongPass!123")
        profile = CustomerProfile.objects.create(user=user, phone_number="+919876543210")
        self.assertIsNotNone(profile.public_id)

        customer_role = Role.objects.get(code="registered_customer")
        UserRole.objects.create(user=user, role=customer_role)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                UserRole.objects.create(user=user, role=customer_role)

    def test_user_role_rejects_vendor_scoped_role_across_all_write_paths(self):
        user = User.objects.create_user(email="seller@example.com", password="StrongPass!123")
        vendor_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)

        with self.assertRaises(ValidationError):
            UserRole(user=user, role=vendor_role).full_clean()

        with self.assertRaises(ValidationError):
            UserRole(user=user, role=vendor_role).save()

        with self.assertRaises(ValidationError):
            UserRole.objects.create(user=user, role=vendor_role)

    def test_user_role_allows_valid_platform_and_customer_roles(self):
        user = User.objects.create_user(email="ops@example.com", password="StrongPass!123")
        platform_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)
        customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)

        r1 = UserRole.objects.create(user=user, role=platform_role)
        r2 = UserRole(user=user, role=customer_role)
        r2.save()
        self.assertEqual(user.user_roles.count(), 2)
        self.assertIsNotNone(r1.public_id)
        self.assertIsNotNone(r2.public_id)

    def test_admin_user_creation_form_works_without_username(self):
        form = ClickBuyUserCreationForm(
            data={
                "email": "AdminFormUser@Example.com",
                "full_name": "Form User",
                "usable_password": "true",
                "password1": "ComplexPass!987",
                "password2": "ComplexPass!987",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        created = form.save()
        self.assertEqual(created.email, "adminformuser@example.com")
        self.assertTrue(created.check_password("ComplexPass!987"))
