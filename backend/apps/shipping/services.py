"""Transactional services for vendor shipping profiles, shipment dispatch, and tracking events."""

import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.catalog.offer_services import commit_reserved_inventory
from apps.catalog.services import CatalogServiceError
from apps.orders.lifecycle import sync_parent_order_status
from apps.orders.models import Order, OrderStatusHistory, VendorOrder, VendorOrderStatus
from common.audit import record_audit_log

from .models import Shipment, ShipmentEvent, ShipmentStatus, VendorShippingProfile
from .tasks import dispatch_shipment_notification


class ShippingServiceError(Exception):
    """Domain error raised by vendor shipping and manual tracking services."""

    def __init__(self, message, code="shipping_error", status_code=400, field=None, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field
        self.details = details if details is not None else ({field: [message]} if field else {})


def _generate_shipment_number():
    return f"SHP-{uuid.uuid4().hex[:12].upper()}"


TERMINAL_SHIPMENT_STATUSES = {
    ShipmentStatus.DELIVERED,
    ShipmentStatus.RETURNED_TO_SENDER,
}

SHIPMENT_ALLOWED_TRANSITIONS = {
    ShipmentStatus.LABEL_CREATED: {ShipmentStatus.DISPATCHED, ShipmentStatus.IN_TRANSIT},
    ShipmentStatus.DISPATCHED: {
        ShipmentStatus.IN_TRANSIT,
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.DELIVERED,
        ShipmentStatus.FAILED_ATTEMPT,
        ShipmentStatus.RETURNED_TO_SENDER,
    },
    ShipmentStatus.IN_TRANSIT: {
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.DELIVERED,
        ShipmentStatus.FAILED_ATTEMPT,
        ShipmentStatus.RETURNED_TO_SENDER,
    },
    ShipmentStatus.OUT_FOR_DELIVERY: {
        ShipmentStatus.DELIVERED,
        ShipmentStatus.FAILED_ATTEMPT,
        ShipmentStatus.RETURNED_TO_SENDER,
    },
    ShipmentStatus.FAILED_ATTEMPT: {
        ShipmentStatus.IN_TRANSIT,
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.DELIVERED,
        ShipmentStatus.RETURNED_TO_SENDER,
    },
    ShipmentStatus.DELIVERED: set(),
    ShipmentStatus.RETURNED_TO_SENDER: set(),
}


def upsert_vendor_shipping_profile(*, vendor, actor, data, request=None):
    """Create or update vendor-level shipping defaults."""
    min_days = data.get("estimated_delivery_min_days", 3)
    max_days = data.get("estimated_delivery_max_days", 7)
    if min_days > max_days:
        raise ShippingServiceError(
            "estimated_delivery_min_days cannot exceed estimated_delivery_max_days.",
            code="invalid_delivery_window",
            status_code=400,
            field="estimated_delivery_min_days",
        )

    with transaction.atomic():
        profile, created = VendorShippingProfile.objects.get_or_create(
            vendor=vendor,
            defaults=data,
        )
        if not created:
            for key, value in data.items():
                setattr(profile, key, value)
            profile.save()

        record_audit_log(
            actor=actor,
            action="shipping_profile.updated" if not created else "shipping_profile.created",
            target_type="VendorShippingProfile",
            target_id=profile.public_id,
            changes={
                "default_carrier_name": profile.default_carrier_name,
                "handling_time_days": profile.handling_time_days,
            },
            request=request,
        )
        return profile


def create_shipment(
    *,
    vendor,
    actor,
    vendor_order_uuid,
    carrier_name,
    tracking_number,
    service_level="standard",
    tracking_url="",
    estimated_delivery_start=None,
    estimated_delivery_end=None,
    notes="",
    request=None,
):
    """Create a vendor shipment, atomically commit reserved stock, and mark sub-order SHIPPED."""
    cleaned_carrier = (carrier_name or "").strip()
    cleaned_tracking = (tracking_number or "").strip()
    if not cleaned_carrier:
        raise ShippingServiceError(
            "carrier_name is required.",
            code="carrier_required",
            status_code=400,
            field="carrier_name",
        )
    if not cleaned_tracking:
        raise ShippingServiceError(
            "tracking_number is required.",
            code="tracking_number_required",
            status_code=400,
            field="tracking_number",
        )

    with transaction.atomic():
        order_id = (
            VendorOrder.objects.filter(public_id=vendor_order_uuid, vendor=vendor)
            .values_list("parent_order_id", flat=True)
            .first()
        )
        if order_id is None:
            raise ShippingServiceError(
                "Vendor sub-order not found.",
                code="vendor_order_not_found",
                status_code=404,
            )
        order = Order.objects.select_for_update(of=("self",)).get(pk=order_id)
        vo = (
            VendorOrder.objects.select_for_update(of=("self",))
            .select_related("parent_order__user", "vendor")
            .filter(public_id=vendor_order_uuid, vendor=vendor)
            .first()
        )
        if vo is None:
            raise ShippingServiceError(
                "Vendor sub-order not found.",
                code="vendor_order_not_found",
                status_code=404,
            )

        if order.payment_status != "succeeded":
            raise ShippingServiceError(
                "Order payment must succeed before creating a shipment.",
                code="payment_required",
                status_code=409,
            )
        if vo.status not in {
            VendorOrderStatus.CONFIRMED,
            VendorOrderStatus.PROCESSING,
            VendorOrderStatus.PACKED,
        }:
            raise ShippingServiceError(
                f"Cannot dispatch shipment for sub-order in status '{vo.status}'.",
                code="invalid_suborder_status",
                status_code=409,
            )

        if not vo.inventory_committed:
            commit_items = [
                {"vendor_offer_id": item.vendor_offer_id, "quantity": item.quantity}
                for item in vo.items.all()
            ]
            try:
                commit_reserved_inventory(
                    commit_items,
                    actor=actor,
                    reference_type="shipment_dispatch",
                    reference_id=vo.sub_order_number,
                )
            except CatalogServiceError as exc:
                raise ShippingServiceError(
                    exc.message, code=exc.code, status_code=exc.status_code
                ) from exc
            vo.inventory_committed = True

        now = timezone.now()
        profile = VendorShippingProfile.objects.filter(vendor=vendor).first()
        if estimated_delivery_start is None and profile is not None:
            estimated_delivery_start = (
                now + timedelta(days=profile.estimated_delivery_min_days)
            ).date()
        if estimated_delivery_end is None and profile is not None:
            estimated_delivery_end = (
                now + timedelta(days=profile.estimated_delivery_max_days)
            ).date()

        if (
            estimated_delivery_start is not None
            and estimated_delivery_end is not None
            and estimated_delivery_start > estimated_delivery_end
        ):
            raise ShippingServiceError(
                "estimated_delivery_start cannot be after estimated_delivery_end.",
                code="invalid_estimated_delivery_dates",
                status_code=400,
                field="estimated_delivery_start",
            )

        shipment = Shipment.objects.create(
            vendor_order=vo,
            vendor=vendor,
            shipment_number=_generate_shipment_number(),
            carrier_name=cleaned_carrier,
            service_level=(service_level or "standard").strip(),
            tracking_number=cleaned_tracking,
            tracking_url=(tracking_url or "").strip(),
            status=ShipmentStatus.DISPATCHED,
            shipped_at=now,
            estimated_delivery_start=estimated_delivery_start,
            estimated_delivery_end=estimated_delivery_end,
            notes=(notes or "").strip(),
            created_by=actor,
        )
        ShipmentEvent.objects.create(
            shipment=shipment,
            status=ShipmentStatus.DISPATCHED,
            description=(notes or "").strip()
            or f"Dispatched via {cleaned_carrier} ({cleaned_tracking})",
            occurred_at=now,
            recorded_by=actor,
        )

        old_vo_status = vo.status
        vo.status = VendorOrderStatus.SHIPPED
        if vo.shipped_at is None:
            vo.shipped_at = now
        vo.save(update_fields=["status", "shipped_at", "inventory_committed", "updated_at"])

        OrderStatusHistory.objects.create(
            target_type="vendor_order",
            parent_order=order,
            vendor_order=vo,
            from_status=old_vo_status,
            to_status=VendorOrderStatus.SHIPPED,
            actor=actor,
            actor_role="vendor",
            reason=f"Dispatched shipment {shipment.shipment_number} via {cleaned_carrier}",
            metadata={
                "shipment_public_id": str(shipment.public_id),
                "tracking_number": cleaned_tracking,
            },
        )
        sync_parent_order_status(
            order,
            actor=actor,
            actor_role="vendor",
            reason=f"Sub-order {vo.sub_order_number} dispatched",
        )
        record_audit_log(
            actor=actor,
            action="shipment.created",
            target_type="Shipment",
            target_id=shipment.public_id,
            changes={
                "vendor_order": vo.sub_order_number,
                "carrier_name": cleaned_carrier,
                "tracking_number": cleaned_tracking,
            },
            request=request,
        )
        dispatch_shipment_notification(
            shipment,
            notification_type="shipment.dispatched",
            title=f"Sub-order {vo.sub_order_number} shipped",
            message=f"Tracking {cleaned_tracking} via {cleaned_carrier}.",
        )
        return shipment


def update_shipment_details(*, vendor, actor, shipment_uuid, data, request=None):
    """Update permitted courier/tracking/ETA metadata on a non-terminal Shipment."""
    with transaction.atomic():
        shipment = (
            Shipment.objects.select_for_update(of=("self",))
            .select_related("vendor_order", "vendor")
            .filter(public_id=shipment_uuid, vendor=vendor)
            .first()
        )
        if shipment is None:
            raise ShippingServiceError(
                "Shipment not found.", code="shipment_not_found", status_code=404
            )
        if shipment.status in TERMINAL_SHIPMENT_STATUSES:
            raise ShippingServiceError(
                f"Cannot modify shipment metadata in terminal status '{shipment.status}'.",
                code="shipment_already_terminal",
                status_code=409,
            )

        next_start = data.get("estimated_delivery_start", shipment.estimated_delivery_start)
        next_end = data.get("estimated_delivery_end", shipment.estimated_delivery_end)
        if next_start is not None and next_end is not None and next_start > next_end:
            raise ShippingServiceError(
                "estimated_delivery_start cannot be after estimated_delivery_end.",
                code="invalid_estimated_delivery_dates",
                status_code=400,
                field="estimated_delivery_start",
            )

        updated = []
        for field in (
            "carrier_name",
            "service_level",
            "tracking_number",
            "tracking_url",
            "estimated_delivery_start",
            "estimated_delivery_end",
            "notes",
        ):
            if field in data:
                val = data[field].strip() if isinstance(data[field], str) else data[field]
                if field in {"carrier_name", "tracking_number"} and not val:
                    raise ShippingServiceError(
                        f"{field} cannot be blank.",
                        code="validation_error",
                        status_code=400,
                        field=field,
                    )
                setattr(shipment, field, val)
                updated.append(field)

        if updated:
            shipment.save(update_fields=[*updated, "updated_at"])
            record_audit_log(
                actor=actor,
                action="shipment.updated",
                target_type="Shipment",
                target_id=shipment.public_id,
                changes={"updated_fields": updated},
                request=request,
            )
        return shipment


def record_shipment_event(
    *,
    vendor,
    actor,
    shipment_uuid,
    status,
    location="",
    description="",
    occurred_at=None,
    request=None,
):
    """Append an immutable manual tracking milestone to a vendor Shipment."""
    with transaction.atomic():
        meta = (
            Shipment.objects.filter(public_id=shipment_uuid, vendor=vendor)
            .values_list("vendor_order__parent_order_id", "vendor_order_id")
            .first()
        )
        if meta is None:
            raise ShippingServiceError(
                "Shipment not found.",
                code="shipment_not_found",
                status_code=404,
            )
        order_id, vo_id = meta
        order = Order.objects.select_for_update(of=("self",)).get(pk=order_id)
        vo = VendorOrder.objects.select_for_update(of=("self",)).get(pk=vo_id)
        shipment = (
            Shipment.objects.select_for_update(of=("self",))
            .select_related("vendor_order__parent_order__user", "vendor")
            .filter(public_id=shipment_uuid, vendor=vendor)
            .first()
        )
        if shipment is None:
            raise ShippingServiceError(
                "Shipment not found.",
                code="shipment_not_found",
                status_code=404,
            )
        if shipment.status in TERMINAL_SHIPMENT_STATUSES:
            raise ShippingServiceError(
                "Cannot record tracking events on shipment in terminal status "
                f"'{shipment.status}'.",
                code="shipment_already_terminal",
                status_code=409,
            )
        if status == shipment.status:
            raise ShippingServiceError(
                f"Shipment is already in status '{status}'.",
                code="duplicate_shipment_transition",
                status_code=409,
            )
        allowed_next = SHIPMENT_ALLOWED_TRANSITIONS.get(shipment.status, set())
        if status not in allowed_next:
            raise ShippingServiceError(
                f"Cannot transition shipment from '{shipment.status}' to '{status}'.",
                code="invalid_shipment_transition",
                status_code=409,
            )

        event_time = occurred_at or timezone.now()
        event = ShipmentEvent.objects.create(
            shipment=shipment,
            status=status,
            location=(location or "").strip(),
            description=(description or "").strip() or f"Shipment status updated to {status}",
            occurred_at=event_time,
            recorded_by=actor,
        )
        shipment.status = status
        update_fields = ["status", "updated_at"]
        if status == ShipmentStatus.DELIVERED:
            shipment.delivered_at = event_time
            update_fields.append("delivered_at")
        shipment.save(update_fields=update_fields)

        if status == ShipmentStatus.DELIVERED and vo.status == VendorOrderStatus.SHIPPED:
            old_vo_status = vo.status
            vo.status = VendorOrderStatus.DELIVERED
            vo.delivered_at = event_time
            vo.save(update_fields=["status", "delivered_at", "updated_at"])
            OrderStatusHistory.objects.create(
                target_type="vendor_order",
                parent_order=order,
                vendor_order=vo,
                from_status=old_vo_status,
                to_status=VendorOrderStatus.DELIVERED,
                actor=actor,
                actor_role="vendor",
                reason=f"Delivered via shipment {shipment.shipment_number}",
                metadata={"shipment_public_id": str(shipment.public_id)},
            )
            sync_parent_order_status(
                order,
                actor=actor,
                actor_role="vendor",
                reason=f"Sub-order {vo.sub_order_number} delivered",
            )

        record_audit_log(
            actor=actor,
            action="shipment.event_recorded",
            target_type="Shipment",
            target_id=shipment.public_id,
            changes={"status": status, "location": event.location},
            request=request,
        )
        dispatch_shipment_notification(
            shipment,
            notification_type=(
                "shipment.delivered"
                if status == ShipmentStatus.DELIVERED
                else "shipment.tracking_updated"
            ),
            title=f"Shipment {shipment.shipment_number}: {status}",
            message=event.description,
        )
        return shipment, event
