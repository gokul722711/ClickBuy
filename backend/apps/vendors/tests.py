"""Focused model and constraint tests for minimal Vendor and VendorMembership."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import CustomerProfile, RBACScope, Role
from apps.vendors.models import MembershipStatus, Vendor, VendorMembership, VendorStatus

User = get_user_model()


class VendorAndMembershipModelTests(TestCase):
    """Verify Vendor identity, VendorMembership constraints, and multi-capability users."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="multi@example.com",
            password="StrongPass!123",
            full_name="Multi Role User",
        )
        self.vendor_owner_role = Role.objects.get(code="vendor_owner", scope=RBACScope.VENDOR)
        self.customer_role = Role.objects.get(code="registered_customer", scope=RBACScope.CUSTOMER)

    def test_vendor_defaults_and_unique_slug(self):
        vendor = Vendor.objects.create(name="Acme Tech", slug="acme-tech")
        self.assertEqual(vendor.status, VendorStatus.PENDING)
        self.assertIsNotNone(vendor.public_id)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Vendor.objects.create(name="Duplicate Acme", slug="acme-tech")

    def test_user_can_be_customer_and_member_of_multiple_vendors(self):
        CustomerProfile.objects.create(user=self.user)
        v1 = Vendor.objects.create(
            name="Vendor One",
            slug="vendor-one",
            status=VendorStatus.APPROVED,
        )
        v2 = Vendor.objects.create(
            name="Vendor Two",
            slug="vendor-two",
            status=VendorStatus.APPROVED,
        )

        m1 = VendorMembership.objects.create(
            user=self.user,
            vendor=v1,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
            is_default=True,
        )
        m2 = VendorMembership.objects.create(
            user=self.user,
            vendor=v2,
            role=self.vendor_owner_role,
            status=MembershipStatus.ACTIVE,
        )

        self.assertIsNotNone(m1.public_id)
        self.assertIsNotNone(m2.public_id)
        self.assertEqual(self.user.vendor_memberships.count(), 2)
        self.assertEqual(self.user.customer_profile.user, self.user)

    def test_membership_unique_per_user_and_vendor(self):
        vendor = Vendor.objects.create(name="Unique Store", slug="unique-store")
        VendorMembership.objects.create(
            user=self.user,
            vendor=vendor,
            role=self.vendor_owner_role,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                VendorMembership.objects.create(
                    user=self.user,
                    vendor=vendor,
                    role=self.vendor_owner_role,
                )

    def test_membership_rejects_non_vendor_roles_across_all_write_paths(self):
        vendor = Vendor.objects.create(name="Scoped Store", slug="scoped-store")
        platform_role = Role.objects.get(code="operations_administrator", scope=RBACScope.PLATFORM)

        for invalid_role in (self.customer_role, platform_role):
            with self.assertRaises(ValidationError):
                VendorMembership(user=self.user, vendor=vendor, role=invalid_role).full_clean()

            with self.assertRaises(ValidationError):
                VendorMembership(user=self.user, vendor=vendor, role=invalid_role).save()

            with self.assertRaises(ValidationError):
                VendorMembership.objects.create(user=self.user, vendor=vendor, role=invalid_role)

    def test_membership_allows_valid_vendor_role_via_save_and_create(self):
        v1 = Vendor.objects.create(name="Store Alpha", slug="store-alpha")
        v2 = Vendor.objects.create(name="Store Beta", slug="store-beta")
        order_manager = Role.objects.get(code="order_manager", scope=RBACScope.VENDOR)

        m1 = VendorMembership.objects.create(
            user=self.user,
            vendor=v1,
            role=self.vendor_owner_role,
        )
        m2 = VendorMembership(user=self.user, vendor=v2, role=order_manager)
        m2.save()
        self.assertEqual(self.user.vendor_memberships.count(), 2)
        self.assertIsNotNone(m1.public_id)
        self.assertIsNotNone(m2.public_id)
