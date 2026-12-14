"""Celery background task definitions for ClickBuy catalogue and inventory alerts."""

from celery import shared_task

from apps.catalog.models import Inventory
from common.models import Notification
from common.notifications import notify_vendor_members_by_permission


def emit_low_stock_alert(inventory_id):
    """Create deduplicated low-stock notifications for inventory/store managers."""
    inventory = (
        Inventory.objects.select_related("vendor", "vendor_offer__product_variant__product")
        .filter(pk=inventory_id)
        .first()
    )
    if inventory is None:
        return 0
    if inventory.quantity_available > inventory.low_stock_threshold:
        return 0

    offer = inventory.vendor_offer
    if Notification.objects.filter(
        vendor=inventory.vendor,
        notification_type="low_stock",
        is_read=False,
        payload__vendor_offer_public_id=str(offer.public_id),
        payload__quantity_on_hand=inventory.quantity_on_hand,
        payload__quantity_reserved=inventory.quantity_reserved,
        payload__low_stock_threshold=inventory.low_stock_threshold,
    ).exists():
        return 0
    variant = offer.product_variant
    product_title = variant.product.get_localized_title()
    created = notify_vendor_members_by_permission(
        vendor=inventory.vendor,
        permission_code="vendor.inventory.manage",
        notification_type="low_stock",
        title=f"Low stock alert: {offer.vendor_sku}",
        message=(
            f"Available stock for '{product_title}' (SKU: {offer.vendor_sku}) "
            f"dropped to {inventory.quantity_available} "
            f"(threshold: {inventory.low_stock_threshold})."
        ),
        payload={
            "vendor_offer_public_id": str(offer.public_id),
            "vendor_sku": offer.vendor_sku,
            "quantity_on_hand": inventory.quantity_on_hand,
            "quantity_reserved": inventory.quantity_reserved,
            "quantity_available": inventory.quantity_available,
            "low_stock_threshold": inventory.low_stock_threshold,
        },
    )
    return len(created)


@shared_task(name="catalog.dispatch_low_stock_alert")
def dispatch_low_stock_alert_task(inventory_id):
    """Celery task wrapper for asynchronous low-stock alert delivery."""
    return emit_low_stock_alert(inventory_id)
