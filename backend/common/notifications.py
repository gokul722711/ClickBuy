"""Notification creation helpers for inventory, moderation, and marketplace workflows."""

from apps.accounts.models import RBACScope
from apps.vendors.models import MembershipStatus, VendorMembership

from .models import Notification


def notify_vendor_members_by_permission(
    *, vendor, permission_code, notification_type, title, message, payload=None
):
    """Create persistent Notification rows for active vendor members holding permission_code."""
    memberships = (
        VendorMembership.objects.select_related("user", "role")
        .filter(
            vendor=vendor,
            status=MembershipStatus.ACTIVE,
            role__is_active=True,
            role__scope=RBACScope.VENDOR,
            role__permissions__code=permission_code,
        )
        .distinct()
    )
    notifications = [
        Notification(
            user=m.user,
            vendor=vendor,
            notification_type=notification_type,
            title=title,
            message=message,
            payload=payload or {},
        )
        for m in memberships
    ]
    if notifications:
        return Notification.objects.bulk_create(notifications)
    return []


def notify_user(*, user, notification_type, title, message, payload=None, vendor=None):
    """Create a single persistent Notification row for a specific user."""
    if user is None:
        return None
    return Notification.objects.create(
        user=user,
        vendor=vendor,
        notification_type=notification_type,
        title=title,
        message=message,
        payload=payload or {},
    )
