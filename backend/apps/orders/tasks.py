"""Notification helpers and Celery task wrappers for order, return, and refund events."""

from celery import shared_task

from apps.orders.models import Order, ReturnRequest, VendorOrder
from common.notifications import notify_user, notify_vendor_members_by_permission


def dispatch_order_created_notifications(order):
    """Persist notifications for customer and each participating vendor on order creation."""
    notify_user(
        user=order.user,
        notification_type="order.created",
        title=f"Order {order.order_number} placed",
        message=(
            f"Your order {order.order_number} ({order.currency} {order.total_amount}) "
            f"has been created with payment status '{order.payment_status}'."
        ),
        payload={
            "order_public_id": str(order.public_id),
            "order_number": order.order_number,
            "payment_status": order.payment_status,
        },
    )
    for vo in order.vendor_orders.select_related("vendor").all():
        notify_vendor_members_by_permission(
            vendor=vo.vendor,
            permission_code="vendor.orders.manage",
            notification_type="vendor.order.created",
            title=f"New sub-order {vo.sub_order_number}",
            message=(
                f"Sub-order {vo.sub_order_number} received for "
                f"{order.currency} {vo.total_amount}."
            ),
            payload={
                "order_public_id": str(order.public_id),
                "vendor_order_public_id": str(vo.public_id),
                "sub_order_number": vo.sub_order_number,
                "status": vo.status,
            },
        )


def dispatch_order_status_notification(vendor_order, *, title, message, notification_type):
    """Persist customer notification when a vendor sub-order changes state."""
    notify_user(
        user=vendor_order.parent_order.user,
        vendor=vendor_order.vendor,
        notification_type=notification_type,
        title=title,
        message=message,
        payload={
            "order_public_id": str(vendor_order.parent_order.public_id),
            "vendor_order_public_id": str(vendor_order.public_id),
            "sub_order_number": vendor_order.sub_order_number,
            "status": vendor_order.status,
        },
    )


@shared_task(ignore_result=True)
def notify_order_created_task(order_id):
    """Celery task entry point to send notifications for a persisted parent order."""
    order = Order.objects.select_related("user").filter(id=order_id).first()
    if order is not None:
        dispatch_order_created_notifications(order)


@shared_task(ignore_result=True)
def notify_return_event_task(return_request_id, event_type):
    """Celery task entry point for asynchronous return workflow notifications."""
    rr = (
        ReturnRequest.objects.select_related(
            "user", "vendor_order__vendor", "vendor_order__parent_order"
        )
        .filter(id=return_request_id)
        .first()
    )
    if rr is None:
        return
    notify_user(
        user=rr.user,
        vendor=rr.vendor_order.vendor,
        notification_type=event_type,
        title=f"Return {rr.return_number} update",
        message=f"Return {rr.return_number} is now '{rr.status}'.",
        payload={
            "return_public_id": str(rr.public_id),
            "return_number": rr.return_number,
            "status": rr.status,
        },
    )


@shared_task(ignore_result=True)
def notify_vendor_order_event_task(vendor_order_id, notification_type, title, message):
    """Celery task entry point for asynchronous vendor sub-order notifications."""
    vo = (
        VendorOrder.objects.select_related("parent_order__user", "vendor")
        .filter(id=vendor_order_id)
        .first()
    )
    if vo is not None:
        dispatch_order_status_notification(
            vo,
            title=title,
            message=message,
            notification_type=notification_type,
        )
