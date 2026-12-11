"""Seed initial configurable system RBAC permissions and roles (PRD Section 4)."""

import uuid

from django.db import migrations

INITIAL_PERMISSIONS = [
    # Platform administration permissions
    ("platform.vendors.review", "platform", "Review and approve or reject vendor registrations"),
    ("platform.vendors.manage", "platform", "Activate, suspend, or reactivate vendors"),
    ("platform.customers.view", "platform", "Search and view customer accounts and security logs"),
    ("platform.customers.manage", "platform", "Apply authorized customer account restrictions"),
    ("platform.catalog.manage", "platform", "Manage categories, brands, attributes, and filters"),
    ("platform.catalog.moderate", "platform", "Review and moderate product listings and offers"),
    ("platform.orders.view", "platform", "Monitor parent orders and vendor sub-orders"),
    ("platform.orders.manage", "platform", "Handle order escalations, cancellations, and returns"),
    ("platform.finance.view", "platform", "View platform payment and financial summaries"),
    ("platform.rbac.manage", "platform", "Configure user roles and permissions"),
    ("platform.settings.manage", "platform", "Manage platform settings and homepage sections"),
    ("platform.audit.view", "platform", "View platform audit logs"),
    # Vendor portal permissions
    ("vendor.profile.manage", "vendor", "Manage vendor business and shipping profile"),
    ("vendor.members.manage", "vendor", "Manage vendor staff members and roles"),
    ("vendor.products.manage", "vendor", "Create and manage vendor offers, variants, and media"),
    ("vendor.inventory.manage", "vendor", "Manage stock quantities and inventory adjustments"),
    ("vendor.orders.manage", "vendor", "Process vendor sub-orders, dispatch, and tracking"),
    ("vendor.returns.manage", "vendor", "Handle permitted vendor cancellations and returns"),
    ("vendor.finance.view", "vendor", "View vendor sales summaries, order totals, and refunds"),
    # Customer portal permissions
    ("customer.profile.manage", "customer", "Manage customer profile and delivery addresses"),
    ("customer.cart.manage", "customer", "Manage shopping cart and checkout"),
    ("customer.orders.view", "customer", "View order history, tracking, and request returns"),
]

INITIAL_ROLES = [
    # 4.1 Platform Administrators
    (
        "super_administrator",
        "platform",
        "Super Administrator",
        [
            "platform.vendors.review",
            "platform.vendors.manage",
            "platform.customers.view",
            "platform.customers.manage",
            "platform.catalog.manage",
            "platform.catalog.moderate",
            "platform.orders.view",
            "platform.orders.manage",
            "platform.finance.view",
            "platform.rbac.manage",
            "platform.settings.manage",
            "platform.audit.view",
        ],
    ),
    (
        "operations_administrator",
        "platform",
        "Operations Administrator",
        [
            "platform.vendors.review",
            "platform.vendors.manage",
            "platform.catalog.manage",
            "platform.catalog.moderate",
            "platform.orders.view",
            "platform.orders.manage",
            "platform.settings.manage",
            "platform.audit.view",
        ],
    ),
    (
        "finance_administrator",
        "platform",
        "Finance Administrator",
        [
            "platform.finance.view",
            "platform.orders.view",
            "platform.audit.view",
        ],
    ),
    (
        "support_administrator",
        "platform",
        "Support Administrator",
        [
            "platform.customers.view",
            "platform.customers.manage",
            "platform.orders.view",
            "platform.orders.manage",
            "platform.vendors.review",
        ],
    ),
    # 4.2 Vendor Users
    (
        "vendor_owner",
        "vendor",
        "Vendor Owner",
        [
            "vendor.profile.manage",
            "vendor.members.manage",
            "vendor.products.manage",
            "vendor.inventory.manage",
            "vendor.orders.manage",
            "vendor.returns.manage",
            "vendor.finance.view",
        ],
    ),
    (
        "store_manager",
        "vendor",
        "Store Manager",
        [
            "vendor.profile.manage",
            "vendor.products.manage",
            "vendor.inventory.manage",
            "vendor.orders.manage",
            "vendor.returns.manage",
            "vendor.finance.view",
        ],
    ),
    (
        "product_manager",
        "vendor",
        "Product Manager",
        ["vendor.products.manage"],
    ),
    (
        "inventory_manager",
        "vendor",
        "Inventory Manager",
        ["vendor.inventory.manage"],
    ),
    (
        "order_manager",
        "vendor",
        "Order Manager",
        ["vendor.orders.manage", "vendor.returns.manage"],
    ),
    (
        "finance_staff",
        "vendor",
        "Finance Staff",
        ["vendor.finance.view"],
    ),
    # 4.3 Customers
    (
        "registered_customer",
        "customer",
        "Registered Customer",
        [
            "customer.profile.manage",
            "customer.cart.manage",
            "customer.orders.view",
        ],
    ),
]


def seed_initial_rbac(apps, schema_editor):
    """Create default system permissions and roles."""
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")

    perm_map = {}
    for code, scope, label in INITIAL_PERMISSIONS:
        perm, _ = Permission.objects.get_or_create(
            code=code,
            defaults={
                "public_id": uuid.uuid4(),
                "scope": scope,
                "name": {"en": label},
                "description": label,
            },
        )
        perm_map[code] = perm

    for code, scope, label, perm_codes in INITIAL_ROLES:
        role, _ = Role.objects.get_or_create(
            code=code,
            defaults={
                "public_id": uuid.uuid4(),
                "scope": scope,
                "name": {"en": label},
                "description": label,
                "is_system": True,
                "is_active": True,
            },
        )
        role.permissions.set([perm_map[c] for c in perm_codes])


def unseed_initial_rbac(apps, schema_editor):
    """Remove seeded system roles and permissions."""
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")

    Role.objects.filter(
        code__in=[entry[0] for entry in INITIAL_ROLES],
        is_system=True,
    ).delete()
    Permission.objects.filter(
        code__in=[entry[0] for entry in INITIAL_PERMISSIONS],
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_initial_rbac, reverse_code=unseed_initial_rbac),
    ]
