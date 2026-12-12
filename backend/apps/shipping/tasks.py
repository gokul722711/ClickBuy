"""Notification helpers and Celery task wrappers for shipping & tracking events."""

from celery import shared_task

from common.notifications import notify_user

from .models import Shipment


def dispatch_shipment_notification(shipment, *, title, message, notification_type):
    """Persist customer notification for shipment dispatch or tracking milestones."""
    vo = shipment.vendor_order
    notify_user(
        user=vo.parent_order.user,
        vendor=shipment.vendor,
        notification_type=notification_type,
        title=title,
        message=message,
        payload={
            "order_public_id": str(vo.parent_order.public_id),
            "vendor_order_public_id": str(vo.public_id),
            "shipment_public_id": str(shipment.public_id),
            "shipment_number": shipment.shipment_number,
            "tracking_number": shipment.tracking_number,
            "carrier_name": shipment.carrier_name,
            "status": shipment.status,
        },
    )


@shared_task(ignore_result=True)
def notify_shipment_update_task(shipment_id, notification_type, title, message):
    """Celery task entry point for asynchronous shipment notifications."""
    shipment = (
        Shipment.objects.select_related("vendor_order__parent_order__user", "vendor")
        .filter(id=shipment_id)
        .first()
    )
    if shipment is not None:
        dispatch_shipment_notification(
            shipment,
            title=title,
            message=message,
            notification_type=notification_type,
        )
