"""Transactional Phase 4 services for orders, payments, cancellations, returns, and refunds."""

import uuid
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.catalog.models import VendorOffer
from apps.catalog.offer_services import release_reserved_inventory, restock_returned_inventory
from apps.catalog.services import CatalogServiceError
from apps.vendors.models import Vendor
from common.audit import record_audit_log
from common.notifications import notify_user, notify_vendor_members_by_permission

from .lifecycle import (
    PRE_DISPATCH_CANCELLABLE_STATUSES,
    VENDOR_FULFILLMENT_TRANSITION_CHOICES,
    OrderServiceError,
    sync_parent_order_status,
    validate_vendor_transition,
)
from .models import (
    Order,
    OrderItem,
    OrderStatusHistory,
    ParentOrderStatus,
    PaymentAttempt,
    PaymentAttemptStatus,
    RefundRecord,
    RefundStatus,
    ReturnItem,
    ReturnRequest,
    ReturnStatus,
    ReturnStatusHistory,
    SimulatedPaymentMethod,
    VendorOrder,
    VendorOrderStatus,
)
from .policies import is_within_return_window
from .tasks import dispatch_order_created_notifications, dispatch_order_status_notification


def _generate_ref(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def _lock_order_then_vendor_order(**filters):
    """Acquire row locks in strict top-down Order -> VendorOrder hierarchy to prevent deadlocks."""
    order_id = (
        VendorOrder.objects.filter(**filters).values_list("parent_order_id", flat=True).first()
    )
    if order_id is None:
        return None, None
    order = (
        Order.objects.select_for_update(of=("self",))
        .select_related("user")
        .filter(pk=order_id)
        .first()
    )
    vo = (
        VendorOrder.objects.select_for_update(of=("self",))
        .select_related("parent_order__user", "vendor")
        .filter(**filters)
        .first()
    )
    if order is None or vo is None:
        return None, None
    return order, vo


def _lock_order_then_return_request(**filters):
    """Acquire row locks in Order -> VendorOrder -> ReturnRequest top-down order."""
    meta = (
        ReturnRequest.objects.filter(**filters)
        .values_list("vendor_order__parent_order_id", "vendor_order_id")
        .first()
    )
    if meta is None:
        return None, None, None
    order_id, vo_id = meta
    order = Order.objects.select_for_update(of=("self",)).filter(pk=order_id).first()
    vo = (
        VendorOrder.objects.select_for_update(of=("self",))
        .select_related("vendor")
        .filter(pk=vo_id)
        .first()
    )
    rr = (
        ReturnRequest.objects.select_for_update(of=("self",))
        .select_related("user", "vendor_order__vendor", "vendor_order__parent_order")
        .filter(**filters)
        .first()
    )
    if order is None or vo is None or rr is None:
        return None, None, None
    return order, vo, rr


def convert_checkout_to_orders(submission, *, actor=None, request=None):
    """
    Idempotently persist Parent Order, VendorOrders, OrderItems, StatusHistory, and PaymentAttempt
    from a completed Phase 3 CheckoutSubmission inside an atomic transaction.
    """
    from .boundaries import build_parent_order_contract

    contract = build_parent_order_contract(submission)

    with transaction.atomic():
        locked_sub = (
            submission.__class__.objects.select_for_update(of=("self",))
            .filter(pk=submission.pk)
            .first()
        )
        existing = Order.objects.filter(checkout_submission=locked_sub).first()
        if existing is not None:
            return existing, False

        payment_succeeded = locked_sub.payment_status == "succeeded"
        now = timezone.now()
        parent_status = (
            ParentOrderStatus.CONFIRMED
            if payment_succeeded
            else ParentOrderStatus.PENDING_CONFIRMATION
        )
        vendor_status = (
            VendorOrderStatus.CONFIRMED
            if payment_succeeded
            else VendorOrderStatus.PENDING_CONFIRMATION
        )

        try:
            with transaction.atomic():
                order = Order.objects.create(
                    checkout_submission=locked_sub,
                    user=locked_sub.user,
                    order_number=contract.order_reference,
                    status=parent_status,
                    payment_status=locked_sub.payment_status,
                    currency=contract.currency,
                    subtotal_amount=Decimal(str(contract.subtotal_amount)),
                    shipping_amount=Decimal(str(contract.shipping_amount)),
                    tax_amount=Decimal(str(contract.tax_amount)),
                    total_amount=Decimal(str(contract.total_amount)),
                    shipping_address_snapshot=contract.shipping_address_snapshot,
                )
        except IntegrityError:
            existing = Order.objects.filter(checkout_submission=locked_sub).first()
            if existing is not None:
                return existing, False
            raise

        OrderStatusHistory.objects.create(
            target_type="parent_order",
            parent_order=order,
            from_status="",
            to_status=parent_status,
            actor=actor or locked_sub.user,
            actor_role="customer" if (actor or locked_sub.user) else "system",
            reason="Order created from checkout",
        )

        vendor_uuids = [sub_c.vendor_public_id for sub_c in contract.vendor_orders]
        vendors_by_uuid = {
            str(v.public_id): v for v in Vendor.objects.filter(public_id__in=vendor_uuids)
        }
        offer_uuids = [
            line.vendor_offer_public_id for sub_c in contract.vendor_orders for line in sub_c.items
        ]
        offers_by_uuid = {
            str(o.public_id): o for o in VendorOffer.objects.filter(public_id__in=offer_uuids)
        }

        for sub_c in contract.vendor_orders:
            vendor = vendors_by_uuid.get(str(sub_c.vendor_public_id))
            if vendor is None:
                raise OrderServiceError(
                    f"Vendor '{sub_c.vendor_public_id}' not found during order conversion.",
                    code="vendor_not_found",
                    status_code=404,
                )

            sub_subtotal = Decimal(str(sub_c.subtotal))
            vo = VendorOrder.objects.create(
                parent_order=order,
                vendor=vendor,
                sub_order_number=sub_c.sub_order_reference,
                vendor_name_snapshot=sub_c.vendor_name,
                vendor_slug_snapshot=sub_c.vendor_slug,
                status=vendor_status,
                subtotal_amount=sub_subtotal,
                shipping_amount=Decimal("0.00"),
                tax_amount=Decimal("0.00"),
                total_amount=sub_subtotal,
                confirmed_at=now if payment_succeeded else None,
            )
            OrderStatusHistory.objects.create(
                target_type="vendor_order",
                parent_order=order,
                vendor_order=vo,
                from_status="",
                to_status=vendor_status,
                actor=actor or locked_sub.user,
                actor_role="customer" if (actor or locked_sub.user) else "system",
                reason="Vendor sub-order created from checkout",
            )

            order_items = []
            for line in sub_c.items:
                offer = offers_by_uuid.get(str(line.vendor_offer_public_id))
                if offer is None:
                    raise OrderServiceError(
                        f"VendorOffer '{line.vendor_offer_public_id}' not found.",
                        code="vendor_offer_not_found",
                        status_code=404,
                    )
                order_items.append(
                    OrderItem(
                        vendor_order=vo,
                        vendor_offer=offer,
                        vendor_sku_snapshot=line.vendor_sku,
                        product_slug_snapshot=line.product_slug,
                        product_title_snapshot=line.product_title,
                        variant_attributes_snapshot=line.variant_attributes or {},
                        unit_price=Decimal(str(line.unit_price)),
                        quantity=line.quantity,
                        line_total=Decimal(str(line.line_total)),
                    )
                )
            OrderItem.objects.bulk_create(order_items)

        PaymentAttempt.objects.create(
            order=order,
            adapter="simulated",
            payment_method=locked_sub.payment_method,
            amount=locked_sub.total_amount,
            currency=locked_sub.currency,
            status=(
                PaymentAttemptStatus.SUCCEEDED
                if payment_succeeded
                else PaymentAttemptStatus.PENDING
            ),
            transaction_reference=locked_sub.payment_reference or _generate_ref("PAY"),
            idempotency_key=f"checkout:{locked_sub.idempotency_key}"[:128],
        )

        record_audit_log(
            actor=actor or locked_sub.user,
            action="order.created",
            target_type="Order",
            target_id=order.public_id,
            changes={
                "order_number": order.order_number,
                "status": order.status,
                "payment_status": order.payment_status,
                "vendor_order_count": len(contract.vendor_orders),
            },
            request=request,
        )
        dispatch_order_created_notifications(order)
        return order, True


def retry_order_payment(
    *,
    user,
    order_uuid,
    idempotency_key,
    payment_method=None,
    simulate_outcome="succeed",
    request=None,
):
    """Idempotently retry simulated payment for an unpaid pending Order."""
    cleaned_key = (idempotency_key or "").strip()
    if not cleaned_key:
        raise OrderServiceError(
            "An idempotency_key or Idempotency-Key header is required.",
            code="idempotency_key_required",
            status_code=400,
            field="idempotency_key",
        )

    with transaction.atomic():
        order = (
            Order.objects.select_for_update(of=("self",))
            .select_related("checkout_submission")
            .filter(public_id=order_uuid, user=user)
            .first()
        )
        if order is None:
            raise OrderServiceError("Order not found.", code="order_not_found", status_code=404)

        existing = PaymentAttempt.objects.filter(order=order, idempotency_key=cleaned_key).first()
        if existing is not None:
            return existing, order, False

        if order.payment_status == "succeeded":
            raise OrderServiceError(
                "Order payment has already succeeded.",
                code="already_paid",
                status_code=409,
            )
        if order.status in {ParentOrderStatus.CANCELLED, ParentOrderStatus.REFUNDED}:
            raise OrderServiceError(
                "Cannot retry payment on a cancelled or refunded order.",
                code="invalid_order_state",
                status_code=409,
            )

        method = (
            payment_method
            or order.checkout_submission.payment_method
            or SimulatedPaymentMethod.SIMULATED_CARD
        )
        tx_ref = _generate_ref("PAY")
        now = timezone.now()

        if simulate_outcome == "succeed":
            attempt_status = PaymentAttemptStatus.SUCCEEDED
            failure_reason = ""
        elif simulate_outcome == "pending":
            attempt_status = PaymentAttemptStatus.PENDING
            failure_reason = ""
        else:
            attempt_status = PaymentAttemptStatus.FAILED
            failure_reason = "Simulated payment retry declined."

        try:
            with transaction.atomic():
                attempt = PaymentAttempt.objects.create(
                    order=order,
                    adapter="simulated",
                    payment_method=method,
                    amount=order.total_amount,
                    currency=order.currency,
                    status=attempt_status,
                    transaction_reference=tx_ref,
                    idempotency_key=cleaned_key,
                    failure_reason=failure_reason,
                )
        except IntegrityError:
            existing = PaymentAttempt.objects.filter(
                order=order, idempotency_key=cleaned_key
            ).first()
            if existing is not None:
                return existing, order, False
            raise

        if attempt_status == PaymentAttemptStatus.SUCCEEDED:
            order.payment_status = "succeeded"
            order.save(update_fields=["payment_status", "updated_at"])
            sub = order.checkout_submission
            sub.payment_status = "succeeded"
            sub.payment_reference = tx_ref
            sub.save(update_fields=["payment_status", "payment_reference", "updated_at"])

            pending_vos = list(
                VendorOrder.objects.select_for_update(of=("self",))
                .select_related("vendor")
                .filter(parent_order=order, status=VendorOrderStatus.PENDING_CONFIRMATION)
            )
            for vo in pending_vos:
                old = vo.status
                vo.status = VendorOrderStatus.CONFIRMED
                vo.confirmed_at = now
                vo.save(update_fields=["status", "confirmed_at", "updated_at"])
                OrderStatusHistory.objects.create(
                    target_type="vendor_order",
                    parent_order=order,
                    vendor_order=vo,
                    from_status=old,
                    to_status=VendorOrderStatus.CONFIRMED,
                    actor=user,
                    actor_role="customer",
                    reason="Confirmed after successful payment retry",
                )
                notify_vendor_members_by_permission(
                    vendor=vo.vendor,
                    permission_code="vendor.orders.manage",
                    notification_type="vendor.order.confirmed",
                    title=f"Sub-order {vo.sub_order_number} confirmed",
                    message=f"Payment succeeded for {vo.sub_order_number}; ready for fulfillment.",
                    payload={"vendor_order_public_id": str(vo.public_id)},
                )
            sync_parent_order_status(
                order,
                actor=user,
                actor_role="customer",
                reason="Payment succeeded on retry",
            )
        else:
            order.payment_status = attempt_status
            order.save(update_fields=["payment_status", "updated_at"])

        record_audit_log(
            actor=user,
            action="order.payment_retry",
            target_type="PaymentAttempt",
            target_id=attempt.public_id,
            changes={"order_number": order.order_number, "status": attempt.status},
            request=request,
        )
        return attempt, order, True


def transition_vendor_order_status(
    *,
    vendor,
    actor,
    vendor_order_uuid,
    target_status,
    note="",
    request=None,
):
    """Advance an authorized vendor sub-order through processing/packed fulfillment stages."""
    if target_status not in VENDOR_FULFILLMENT_TRANSITION_CHOICES:
        raise OrderServiceError(
            "Invalid vendor fulfillment status. Use shipment creation to ship orders.",
            code="invalid_target_status",
            status_code=400,
            field="status",
        )

    with transaction.atomic():
        order, vo = _lock_order_then_vendor_order(public_id=vendor_order_uuid, vendor=vendor)
        if vo is None:
            raise OrderServiceError(
                "Vendor sub-order not found.",
                code="vendor_order_not_found",
                status_code=404,
            )

        if order.payment_status != "succeeded":
            raise OrderServiceError(
                "Order payment must succeed before fulfillment can proceed.",
                code="payment_required",
                status_code=409,
            )

        validate_vendor_transition(vo.status, target_status)
        old_status = vo.status
        vo.status = target_status
        vo.save(update_fields=["status", "updated_at"])

        OrderStatusHistory.objects.create(
            target_type="vendor_order",
            parent_order=order,
            vendor_order=vo,
            from_status=old_status,
            to_status=target_status,
            actor=actor,
            actor_role="vendor",
            reason=(note or "").strip() or f"Vendor updated status to {target_status}",
        )
        sync_parent_order_status(
            order,
            actor=actor,
            actor_role="vendor",
            reason=f"Sub-order {vo.sub_order_number} transitioned to {target_status}",
        )
        record_audit_log(
            actor=actor,
            action="vendor_order.status_updated",
            target_type="VendorOrder",
            target_id=vo.public_id,
            changes={"from_status": old_status, "to_status": target_status},
            request=request,
        )
        dispatch_order_status_notification(
            vo,
            title=f"Sub-order {vo.sub_order_number} is {target_status}",
            message=(
                f"Vendor {vo.vendor_name_snapshot} updated your sub-order to '{target_status}'."
            ),
            notification_type="order.status_updated",
        )
        return vo


def _cancel_locked_vendor_order(vo, order, *, actor, actor_role, reason, request=None):
    if vo.status not in PRE_DISPATCH_CANCELLABLE_STATUSES or vo.inventory_committed:
        raise OrderServiceError(
            f"Sub-order '{vo.sub_order_number}' cannot be cancelled in status '{vo.status}'.",
            code="cancellation_not_allowed",
            status_code=409,
        )

    release_items = [
        {"vendor_offer_id": item.vendor_offer_id, "quantity": item.quantity}
        for item in vo.items.all()
    ]
    try:
        release_reserved_inventory(
            release_items,
            actor=actor,
            reference_type="vendor_order_cancellation",
            reference_id=vo.sub_order_number,
        )
    except CatalogServiceError as exc:
        raise OrderServiceError(exc.message, code=exc.code, status_code=exc.status_code) from exc

    now = timezone.now()
    old_status = vo.status
    cleaned_reason = (reason or "").strip()
    vo.status = VendorOrderStatus.CANCELLED
    vo.cancelled_at = now
    vo.cancellation_reason = cleaned_reason
    vo.cancelled_by = actor
    vo.save(
        update_fields=[
            "status",
            "cancelled_at",
            "cancellation_reason",
            "cancelled_by",
            "updated_at",
        ]
    )

    OrderStatusHistory.objects.create(
        target_type="vendor_order",
        parent_order=order,
        vendor_order=vo,
        from_status=old_status,
        to_status=VendorOrderStatus.CANCELLED,
        actor=actor,
        actor_role=actor_role,
        reason=cleaned_reason,
    )
    sync_parent_order_status(
        order,
        actor=actor,
        actor_role=actor_role,
        reason=f"Sub-order {vo.sub_order_number} cancelled",
    )
    if order.status == ParentOrderStatus.CANCELLED:
        order.cancelled_at = now
        order.cancellation_reason = cleaned_reason
        order.cancelled_by = actor
        order.save(
            update_fields=["cancelled_at", "cancellation_reason", "cancelled_by", "updated_at"]
        )

    record_audit_log(
        actor=actor,
        action="vendor_order.cancelled",
        target_type="VendorOrder",
        target_id=vo.public_id,
        changes={
            "actor_role": actor_role,
            "from_status": old_status,
            "to_status": VendorOrderStatus.CANCELLED,
            "reason": cleaned_reason,
        },
        request=request,
    )
    dispatch_order_status_notification(
        vo,
        title=f"Sub-order {vo.sub_order_number} cancelled",
        message=f"Sub-order {vo.sub_order_number} has been cancelled.",
        notification_type="order.cancelled",
    )
    notify_vendor_members_by_permission(
        vendor=vo.vendor,
        permission_code="vendor.orders.manage",
        notification_type="vendor.order.cancelled",
        title=f"Sub-order {vo.sub_order_number} cancelled",
        message=f"Sub-order {vo.sub_order_number} was cancelled ({actor_role}).",
        payload={"vendor_order_public_id": str(vo.public_id), "reason": cleaned_reason},
    )
    return vo


def cancel_vendor_order(
    *,
    actor,
    actor_role,
    vendor_order_uuid,
    reason,
    vendor=None,
    request=None,
):
    """Cancel one pre-dispatch VendorOrder (scoped by customer, vendor, or platform admin)."""
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise OrderServiceError(
            "A cancellation reason is required.",
            code="reason_required",
            status_code=400,
            field="reason",
        )

    with transaction.atomic():
        filters = {"public_id": vendor_order_uuid}
        if actor_role == "customer":
            filters["parent_order__user"] = actor
        elif actor_role == "vendor":
            if vendor is None:
                raise OrderServiceError(
                    "Vendor context required.", code="vendor_required", status_code=403
                )
            filters["vendor"] = vendor
        elif actor_role != "admin":
            raise OrderServiceError("Invalid actor role.", code="forbidden", status_code=403)

        order, vo = _lock_order_then_vendor_order(**filters)
        if vo is None:
            raise OrderServiceError(
                "Vendor sub-order not found.",
                code="vendor_order_not_found",
                status_code=404,
            )
        return _cancel_locked_vendor_order(
            vo,
            order,
            actor=actor,
            actor_role=actor_role,
            reason=cleaned_reason,
            request=request,
        )


def cancel_customer_order(*, user, order_uuid, reason, request=None):
    """Cancel an entire customer Order when all non-cancelled sub-orders remain pre-dispatch."""
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise OrderServiceError(
            "A cancellation reason is required.",
            code="reason_required",
            status_code=400,
            field="reason",
        )

    with transaction.atomic():
        order = (
            Order.objects.select_for_update(of=("self",))
            .filter(public_id=order_uuid, user=user)
            .first()
        )
        if order is None:
            raise OrderServiceError("Order not found.", code="order_not_found", status_code=404)

        sub_orders = list(
            VendorOrder.objects.select_for_update(of=("self",))
            .select_related("vendor")
            .filter(parent_order=order)
            .order_by("id")
        )
        active = [vo for vo in sub_orders if vo.status != VendorOrderStatus.CANCELLED]
        if not active:
            raise OrderServiceError(
                "Order is already cancelled.",
                code="already_cancelled",
                status_code=409,
            )

        blocked = [
            vo.sub_order_number
            for vo in active
            if vo.status not in PRE_DISPATCH_CANCELLABLE_STATUSES or vo.inventory_committed
        ]
        if blocked:
            raise OrderServiceError(
                "One or more sub-orders have already been dispatched and cannot "
                "be cancelled as a whole.",
                code="order_partially_dispatched",
                status_code=409,
                details={"dispatched_sub_orders": blocked},
            )

        for vo in active:
            _cancel_locked_vendor_order(
                vo,
                order,
                actor=user,
                actor_role="customer",
                reason=cleaned_reason,
                request=request,
            )
        order.refresh_from_db()
        return order


def create_return_request(
    *,
    user,
    vendor_order_uuid,
    items,
    reason,
    description="",
    request=None,
):
    """Create a partial or full customer ReturnRequest for a delivered VendorOrder."""
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise OrderServiceError(
            "A return reason is required.",
            code="reason_required",
            status_code=400,
            field="reason",
        )
    if not items:
        raise OrderServiceError(
            "At least one order item must be selected for return.",
            code="return_items_required",
            status_code=400,
            field="items",
        )

    with transaction.atomic():
        order, vo = _lock_order_then_vendor_order(
            public_id=vendor_order_uuid, parent_order__user=user
        )
        if vo is None:
            raise OrderServiceError(
                "Vendor sub-order not found.",
                code="vendor_order_not_found",
                status_code=404,
            )

        if vo.status not in {
            VendorOrderStatus.DELIVERED,
            VendorOrderStatus.RETURN_REQUESTED,
            VendorOrderStatus.RETURNED,
        }:
            raise OrderServiceError(
                "Returns can only be requested for delivered sub-orders.",
                code="return_not_eligible",
                status_code=409,
            )
        if not is_within_return_window(vo):
            raise OrderServiceError(
                "The return eligibility window for this sub-order has expired.",
                code="return_window_expired",
                status_code=409,
            )

        requested_by_item = {}
        for entry in items:
            item_uuid = str(entry["order_item_public_id"])
            qty = int(entry["quantity"])
            if qty <= 0:
                raise OrderServiceError(
                    "Return quantity must be positive.",
                    code="invalid_quantity",
                    status_code=400,
                    field="items",
                )
            requested_by_item[item_uuid] = requested_by_item.get(item_uuid, 0) + qty

        order_items = {
            str(oi.public_id): oi
            for oi in OrderItem.objects.select_for_update(of=("self",)).filter(
                vendor_order=vo, public_id__in=requested_by_item.keys()
            )
        }
        if len(order_items) != len(requested_by_item):
            raise OrderServiceError(
                "One or more order items do not belong to this sub-order.",
                code="order_item_not_found",
                status_code=404,
                field="items",
            )

        existing_claims = dict(
            ReturnItem.objects.filter(
                order_item__vendor_order=vo,
                return_request__status__in=[
                    ReturnStatus.REQUESTED,
                    ReturnStatus.APPROVED,
                    ReturnStatus.RECEIVED,
                    ReturnStatus.REFUNDED,
                ],
            )
            .values_list("order_item_id")
            .annotate(total_qty=Sum("quantity"))
        )

        validated_lines = []
        for item_uuid, qty in requested_by_item.items():
            oi = order_items[item_uuid]
            claimed = int(existing_claims.get(oi.id) or 0)
            remaining = oi.quantity - max(claimed, oi.refunded_quantity)
            if qty > remaining:
                raise OrderServiceError(
                    f"Requested return quantity ({qty}) exceeds returnable quantity "
                    f"({remaining}) for SKU '{oi.vendor_sku_snapshot}'.",
                    code="return_quantity_exceeded",
                    status_code=409,
                    field="items",
                )
            validated_lines.append((oi, qty))

        return_request = ReturnRequest.objects.create(
            vendor_order=vo,
            user=user,
            return_number=_generate_ref("RET"),
            status=ReturnStatus.REQUESTED,
            reason=cleaned_reason,
            description=(description or "").strip(),
        )
        ReturnItem.objects.bulk_create(
            [
                ReturnItem(return_request=return_request, order_item=oi, quantity=qty)
                for oi, qty in validated_lines
            ]
        )
        ReturnStatusHistory.objects.create(
            return_request=return_request,
            from_status="",
            to_status=ReturnStatus.REQUESTED,
            actor=user,
            note=cleaned_reason,
        )

        if vo.status in {VendorOrderStatus.DELIVERED, VendorOrderStatus.RETURNED}:
            old_vo_status = vo.status
            vo.status = VendorOrderStatus.RETURN_REQUESTED
            vo.save(update_fields=["status", "updated_at"])
            OrderStatusHistory.objects.create(
                target_type="vendor_order",
                parent_order=order,
                vendor_order=vo,
                from_status=old_vo_status,
                to_status=VendorOrderStatus.RETURN_REQUESTED,
                actor=user,
                actor_role="customer",
                reason=f"Return requested ({return_request.return_number})",
            )
            sync_parent_order_status(
                order,
                actor=user,
                actor_role="customer",
                reason=f"Return requested on {vo.sub_order_number}",
            )

        record_audit_log(
            actor=user,
            action="return.requested",
            target_type="ReturnRequest",
            target_id=return_request.public_id,
            changes={
                "return_number": return_request.return_number,
                "vendor_order": vo.sub_order_number,
            },
            request=request,
        )
        notify_vendor_members_by_permission(
            vendor=vo.vendor,
            permission_code="vendor.returns.manage",
            notification_type="vendor.return.requested",
            title=f"Return request {return_request.return_number}",
            message=f"Customer requested a return on sub-order {vo.sub_order_number}.",
            payload={
                "return_public_id": str(return_request.public_id),
                "vendor_order_public_id": str(vo.public_id),
            },
        )
        return return_request


def decide_return_request(
    *,
    actor,
    actor_role,
    return_uuid,
    decision,
    note="",
    restock_on_receive=True,
    vendor=None,
    request=None,
):
    """Approve or reject a pending customer ReturnRequest (vendor or platform admin)."""
    if decision not in {"approve", "reject"}:
        raise OrderServiceError(
            "Decision must be 'approve' or 'reject'.",
            code="invalid_decision",
            status_code=400,
            field="decision",
        )

    with transaction.atomic():
        filters = {"public_id": return_uuid}
        if actor_role == "vendor":
            if vendor is None:
                raise OrderServiceError(
                    "Vendor context required.", code="vendor_required", status_code=403
                )
            filters["vendor_order__vendor"] = vendor
        elif actor_role != "admin":
            raise OrderServiceError("Invalid actor role.", code="forbidden", status_code=403)

        order, vo, rr = _lock_order_then_return_request(**filters)
        if rr is None:
            raise OrderServiceError(
                "Return request not found.", code="return_not_found", status_code=404
            )
        if rr.status != ReturnStatus.REQUESTED:
            raise OrderServiceError(
                f"Cannot '{decision}' return request in status '{rr.status}'.",
                code="invalid_return_status",
                status_code=409,
            )

        old_status = rr.status
        next_status = ReturnStatus.APPROVED if decision == "approve" else ReturnStatus.REJECTED
        rr.status = next_status
        rr.decision_note = (note or "").strip()
        rr.decided_by = actor
        rr.decided_at = timezone.now()
        rr.restock_on_receive = bool(restock_on_receive)
        rr.save(
            update_fields=[
                "status",
                "decision_note",
                "decided_by",
                "decided_at",
                "restock_on_receive",
                "updated_at",
            ]
        )
        ReturnStatusHistory.objects.create(
            return_request=rr,
            from_status=old_status,
            to_status=next_status,
            actor=actor,
            note=rr.decision_note or f"Return {next_status} by {actor_role}",
        )

        if next_status == ReturnStatus.REJECTED and vo.status == VendorOrderStatus.RETURN_REQUESTED:
            other_open = ReturnRequest.objects.filter(
                vendor_order=vo,
                status__in=[ReturnStatus.REQUESTED, ReturnStatus.APPROVED],
            ).exists()
            if not other_open:
                vo.status = VendorOrderStatus.DELIVERED
                vo.save(update_fields=["status", "updated_at"])
                OrderStatusHistory.objects.create(
                    target_type="vendor_order",
                    parent_order=order,
                    vendor_order=vo,
                    from_status=VendorOrderStatus.RETURN_REQUESTED,
                    to_status=VendorOrderStatus.DELIVERED,
                    actor=actor,
                    actor_role=actor_role,
                    reason=f"Return {rr.return_number} rejected",
                )
                sync_parent_order_status(
                    order,
                    actor=actor,
                    actor_role=actor_role,
                    reason=f"Return {rr.return_number} rejected",
                )

        record_audit_log(
            actor=actor,
            action=f"return.{next_status}",
            target_type="ReturnRequest",
            target_id=rr.public_id,
            changes={"from_status": old_status, "to_status": next_status, "note": rr.decision_note},
            request=request,
        )
        notify_user(
            user=rr.user,
            vendor=vo.vendor,
            notification_type=f"return.{next_status}",
            title=f"Return {rr.return_number} {next_status}",
            message=f"Your return request {rr.return_number} was {next_status}.",
            payload={"return_public_id": str(rr.public_id), "status": next_status},
        )
        return rr


def mark_return_received(
    *,
    actor,
    actor_role,
    return_uuid,
    note="",
    restock=None,
    vendor=None,
    request=None,
):
    """Mark an approved return as physically received and restock inventory when enabled."""
    with transaction.atomic():
        filters = {"public_id": return_uuid}
        if actor_role == "vendor":
            if vendor is None:
                raise OrderServiceError(
                    "Vendor context required.", code="vendor_required", status_code=403
                )
            filters["vendor_order__vendor"] = vendor
        elif actor_role != "admin":
            raise OrderServiceError("Invalid actor role.", code="forbidden", status_code=403)

        order, vo, rr = _lock_order_then_return_request(**filters)
        if rr is None:
            raise OrderServiceError(
                "Return request not found.", code="return_not_found", status_code=404
            )
        if rr.status != ReturnStatus.APPROVED:
            raise OrderServiceError(
                f"Only approved returns can be marked received (current status: '{rr.status}').",
                code="invalid_return_status",
                status_code=409,
            )

        should_restock = rr.restock_on_receive if restock is None else bool(restock)
        if should_restock:
            restock_items = [
                {"vendor_offer_id": ri.order_item.vendor_offer_id, "quantity": ri.quantity}
                for ri in rr.items.select_related("order_item").all()
            ]
            try:
                restock_returned_inventory(
                    restock_items,
                    actor=actor,
                    reference_type="return_request",
                    reference_id=rr.return_number,
                )
            except CatalogServiceError as exc:
                raise OrderServiceError(
                    exc.message, code=exc.code, status_code=exc.status_code
                ) from exc

        now = timezone.now()
        rr.status = ReturnStatus.RECEIVED
        rr.received_at = now
        rr.restock_on_receive = should_restock
        rr.save(update_fields=["status", "received_at", "restock_on_receive", "updated_at"])
        ReturnStatusHistory.objects.create(
            return_request=rr,
            from_status=ReturnStatus.APPROVED,
            to_status=ReturnStatus.RECEIVED,
            actor=actor,
            note=(note or "").strip()
            or (
                "Return received and inventory restocked"
                if should_restock
                else "Return received (no restock)"
            ),
        )

        other_open = ReturnRequest.objects.filter(
            vendor_order=vo,
            status__in=[ReturnStatus.REQUESTED, ReturnStatus.APPROVED],
        ).exists()
        old_vo_status = vo.status
        if not other_open and vo.status in {
            VendorOrderStatus.RETURN_REQUESTED,
            VendorOrderStatus.DELIVERED,
        }:
            vo.status = VendorOrderStatus.RETURNED
            vo.save(update_fields=["status", "updated_at"])
            OrderStatusHistory.objects.create(
                target_type="vendor_order",
                parent_order=order,
                vendor_order=vo,
                from_status=old_vo_status,
                to_status=VendorOrderStatus.RETURNED,
                actor=actor,
                actor_role=actor_role,
                reason=f"Return {rr.return_number} received",
            )
            sync_parent_order_status(
                order,
                actor=actor,
                actor_role=actor_role,
                reason=f"Return {rr.return_number} received",
            )

        record_audit_log(
            actor=actor,
            action="return.received",
            target_type="ReturnRequest",
            target_id=rr.public_id,
            changes={"restocked": should_restock, "vendor_order_status": vo.status},
            request=request,
        )
        notify_user(
            user=rr.user,
            vendor=vo.vendor,
            notification_type="return.received",
            title=f"Return {rr.return_number} received",
            message=f"Return {rr.return_number} has been received by the vendor.",
            payload={"return_public_id": str(rr.public_id), "status": rr.status},
        )
        return rr


def create_simulated_refund(
    *,
    admin_user,
    vendor_order_uuid,
    idempotency_key,
    amount=None,
    return_uuid=None,
    reason="",
    simulate_outcome="succeed",
    request=None,
):
    """Idempotently issue a simulated full or partial RefundRecord under platform RBAC."""
    cleaned_key = (idempotency_key or "").strip()
    if not cleaned_key:
        raise OrderServiceError(
            "An idempotency_key or Idempotency-Key header is required for refunds.",
            code="idempotency_key_required",
            status_code=400,
            field="idempotency_key",
        )

    with transaction.atomic():
        order, vo = _lock_order_then_vendor_order(public_id=vendor_order_uuid)
        if vo is None:
            raise OrderServiceError(
                "Vendor sub-order not found.",
                code="vendor_order_not_found",
                status_code=404,
            )

        existing = RefundRecord.objects.filter(order=order, idempotency_key=cleaned_key).first()
        if existing is not None:
            return existing, False

        if order.payment_status != "succeeded":
            raise OrderServiceError(
                "Cannot issue a refund for an order whose payment has not succeeded.",
                code="unpaid_order_refund_blocked",
                status_code=409,
            )

        remaining = vo.total_amount - vo.refunded_amount
        if vo.status == VendorOrderStatus.REFUNDED or remaining <= Decimal("0.00"):
            raise OrderServiceError(
                "Sub-order has already been fully refunded.",
                code="already_fully_refunded",
                status_code=409,
            )

        rr = None
        if return_uuid is not None:
            rr = (
                ReturnRequest.objects.select_for_update(of=("self",))
                .filter(public_id=return_uuid, vendor_order=vo)
                .first()
            )
            if rr is None:
                raise OrderServiceError(
                    "Return request not found for this sub-order.",
                    code="return_not_found",
                    status_code=404,
                    field="return_public_id",
                )
            if rr.status == ReturnStatus.APPROVED and rr.restock_on_receive:
                raise OrderServiceError(
                    f"Return request '{rr.return_number}' must be marked received "
                    "(restocked) before refunding.",
                    code="return_not_received_yet",
                    status_code=409,
                )
            if rr.status not in {ReturnStatus.APPROVED, ReturnStatus.RECEIVED}:
                raise OrderServiceError(
                    f"Return request '{rr.return_number}' must be approved or received "
                    "before refunding.",
                    code="return_not_ready_for_refund",
                    status_code=409,
                )
        elif vo.status not in {VendorOrderStatus.CANCELLED, VendorOrderStatus.RETURNED}:
            raise OrderServiceError(
                "Refund without a linked return requires the sub-order to be "
                "cancelled or returned.",
                code="refund_not_eligible",
                status_code=409,
            )

        if amount is None:
            if rr is not None:
                rr_total = sum(
                    ri.order_item.unit_price * ri.quantity
                    for ri in rr.items.select_related("order_item").all()
                )
                refund_amount = min(rr_total, remaining)
            else:
                refund_amount = remaining
        else:
            refund_amount = Decimal(str(amount)).quantize(Decimal("0.01"))

        if refund_amount <= Decimal("0.00") or refund_amount > remaining:
            raise OrderServiceError(
                f"Refund amount ({refund_amount}) must be > 0 and <= remaining "
                f"balance ({remaining}).",
                code="invalid_refund_amount",
                status_code=409,
                field="amount",
            )

        refund_status = (
            RefundStatus.SUCCEEDED if simulate_outcome == "succeed" else RefundStatus.FAILED
        )
        now = timezone.now()
        try:
            with transaction.atomic():
                refund = RefundRecord.objects.create(
                    order=order,
                    vendor_order=vo,
                    return_request=rr,
                    idempotency_key=cleaned_key,
                    amount=refund_amount,
                    currency=order.currency,
                    status=refund_status,
                    adapter="simulated",
                    transaction_reference=_generate_ref("REF"),
                    initiated_by=admin_user,
                    reason=(reason or "").strip()
                    or (
                        f"Refund for return {rr.return_number}"
                        if rr
                        else "Order cancellation refund"
                    ),
                    failure_reason=""
                    if refund_status == RefundStatus.SUCCEEDED
                    else "Simulated refund failure.",
                    processed_at=now if refund_status == RefundStatus.SUCCEEDED else None,
                )
        except IntegrityError:
            existing = RefundRecord.objects.filter(order=order, idempotency_key=cleaned_key).first()
            if existing is not None:
                return existing, False
            raise

        if refund_status == RefundStatus.SUCCEEDED:
            vo.refunded_amount += refund_amount
            vo.save(update_fields=["refunded_amount", "updated_at"])
            order.refunded_amount += refund_amount
            order.save(update_fields=["refunded_amount", "updated_at"])

            if rr is not None:
                old_rr_status = rr.status
                for ri in rr.items.select_related("order_item").all():
                    oi = ri.order_item
                    oi.refunded_quantity = min(oi.quantity, oi.refunded_quantity + ri.quantity)
                    oi.save(update_fields=["refunded_quantity", "updated_at"])
                rr.status = ReturnStatus.REFUNDED
                rr.save(update_fields=["status", "updated_at"])
                ReturnStatusHistory.objects.create(
                    return_request=rr,
                    from_status=old_rr_status,
                    to_status=ReturnStatus.REFUNDED,
                    actor=admin_user,
                    note=(
                        f"Refund {refund.transaction_reference} succeeded "
                        f"({refund.currency} {refund.amount})"
                    ),
                )

            if vo.refunded_amount >= vo.total_amount:
                old_vo_status = vo.status
                vo.status = VendorOrderStatus.REFUNDED
                vo.save(update_fields=["status", "updated_at"])
                OrderStatusHistory.objects.create(
                    target_type="vendor_order",
                    parent_order=order,
                    vendor_order=vo,
                    from_status=old_vo_status,
                    to_status=VendorOrderStatus.REFUNDED,
                    actor=admin_user,
                    actor_role="admin",
                    reason=f"Fully refunded ({refund.transaction_reference})",
                )
                sync_parent_order_status(
                    order,
                    actor=admin_user,
                    actor_role="admin",
                    reason=f"Sub-order {vo.sub_order_number} refunded",
                )

        record_audit_log(
            actor=admin_user,
            action="refund.created",
            target_type="RefundRecord",
            target_id=refund.public_id,
            changes={
                "vendor_order": vo.sub_order_number,
                "amount": str(refund.amount),
                "status": refund.status,
                "transaction_reference": refund.transaction_reference,
            },
            request=request,
        )
        notify_user(
            user=order.user,
            vendor=vo.vendor,
            notification_type="refund.processed"
            if refund_status == RefundStatus.SUCCEEDED
            else "refund.failed",
            title=f"Refund {refund.transaction_reference} ({refund.status})",
            message=f"Simulated refund of {refund.currency} {refund.amount} is '{refund.status}'.",
            payload={
                "refund_public_id": str(refund.public_id),
                "transaction_reference": refund.transaction_reference,
                "status": refund.status,
                "amount": str(refund.amount),
            },
        )
        return refund, True
