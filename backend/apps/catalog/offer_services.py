"""Business services for VendorOffer CRUD, offer moderation, and transaction-safe Inventory."""

from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.vendors.models import VendorStatus
from common.audit import record_audit_log
from common.notifications import notify_vendor_members_by_permission

from .models import (
    CatalogModerationLog,
    Inventory,
    ModerationStatus,
    OfferModerationStatus,
    OfferStatus,
    ProductVariant,
    StockMovement,
    StockMovementType,
    VendorOffer,
)
from .services import CatalogServiceError
from .tasks import emit_low_stock_alert


def _validate_offer_commercial_terms(
    *,
    price,
    compare_at_price=None,
    handling_time_days=1,
    min_order_qty=1,
    max_order_qty=None,
):
    if price is None or Decimal(price) <= 0:
        raise CatalogServiceError(
            "Offer price must be greater than zero.",
            code="invalid_offer_price",
            status_code=400,
            field="price",
        )
    if compare_at_price is not None and Decimal(compare_at_price) < Decimal(price):
        raise CatalogServiceError(
            "compare_at_price cannot be lower than price.",
            code="invalid_compare_at_price",
            status_code=400,
            field="compare_at_price",
        )
    if handling_time_days is not None and handling_time_days < 0:
        raise CatalogServiceError(
            "handling_time_days cannot be negative.",
            code="invalid_handling_time",
            status_code=400,
            field="handling_time_days",
        )
    if min_order_qty is not None and min_order_qty < 1:
        raise CatalogServiceError(
            "min_order_qty must be at least 1.",
            code="invalid_min_order_qty",
            status_code=400,
            field="min_order_qty",
        )
    if max_order_qty is not None and max_order_qty < (min_order_qty or 1):
        raise CatalogServiceError(
            "max_order_qty cannot be less than min_order_qty.",
            code="invalid_max_order_qty",
            status_code=400,
            field="max_order_qty",
        )


def _ensure_variant_eligible_for_offer(product_variant):
    product = product_variant.product
    if product.moderation_status != ModerationStatus.APPROVED or not product.is_active:
        raise CatalogServiceError(
            "Vendor offers can only be attached to approved, active canonical products.",
            code="canonical_product_not_approved",
            status_code=400,
            field="product_variant_public_id",
        )
    if product.merged_into_id is not None:
        raise CatalogServiceError(
            "This canonical product was merged into another record.",
            code="canonical_product_merged",
            status_code=400,
            field="product_variant_public_id",
        )
    if not product_variant.is_active:
        raise CatalogServiceError(
            "Cannot attach a vendor offer to an inactive product variant.",
            code="product_variant_inactive",
            status_code=400,
            field="product_variant_public_id",
        )


def _get_offer_with_inventory(vendor, offer_uuid):
    return (
        VendorOffer.objects.select_related(
            "vendor", "product_variant__product", "inventory"
        )
        .filter(vendor=vendor, public_id=offer_uuid)
        .first()
    )


def create_vendor_offer(*, vendor, actor, data, request=None):
    """Create a vendor-specific offer and 1:1 Inventory against an approved canonical variant."""
    if vendor.status != VendorStatus.APPROVED:
        raise CatalogServiceError(
            "Only approved vendors can create commercial offers.",
            code="vendor_not_approved",
            status_code=403,
        )

    variant = data["product_variant"]
    _ensure_variant_eligible_for_offer(variant)

    price = data["price"]
    compare_at_price = data.get("compare_at_price")
    handling_time_days = data.get("handling_time_days", 1)
    min_order_qty = data.get("min_order_qty", 1)
    max_order_qty = data.get("max_order_qty")
    _validate_offer_commercial_terms(
        price=price,
        compare_at_price=compare_at_price,
        handling_time_days=handling_time_days,
        min_order_qty=min_order_qty,
        max_order_qty=max_order_qty,
    )

    requested_status = data.get("status", OfferStatus.DRAFT)
    if requested_status not in {OfferStatus.DRAFT, OfferStatus.ACTIVE, OfferStatus.PAUSED}:
        raise CatalogServiceError(
            f"Initial offer status cannot be '{requested_status}'.",
            code="invalid_offer_status",
            status_code=400,
            field="status",
        )

    vendor_sku = data["vendor_sku"].strip()
    if VendorOffer.objects.filter(vendor=vendor, vendor_sku=vendor_sku).exists():
        raise CatalogServiceError(
            f"Vendor SKU '{vendor_sku}' already exists for this vendor.",
            code="duplicate_vendor_sku",
            status_code=409,
            field="vendor_sku",
        )
    if VendorOffer.objects.filter(vendor=vendor, product_variant=variant).exists():
        raise CatalogServiceError(
            "This vendor already has an offer for this product variant.",
            code="duplicate_vendor_variant_offer",
            status_code=409,
            field="product_variant_public_id",
        )

    initial_qty = int(data.get("initial_quantity", 0))
    low_stock_threshold = int(data.get("low_stock_threshold", 5))
    if initial_qty < 0 or low_stock_threshold < 0:
        raise CatalogServiceError(
            "Inventory quantities cannot be negative.",
            code="invalid_inventory_quantity",
            status_code=400,
        )

    currency = data.get("currency") or getattr(settings, "CLICKBUY_DEFAULT_CURRENCY", "INR")
    try:
        with transaction.atomic():
            offer = VendorOffer.objects.create(
                vendor=vendor,
                product_variant=variant,
                vendor_sku=vendor_sku,
                price=price,
                compare_at_price=compare_at_price,
                currency=currency,
                handling_time_days=handling_time_days,
                min_order_qty=min_order_qty,
                max_order_qty=max_order_qty,
                status=requested_status,
                moderation_status=OfferModerationStatus.APPROVED,
            )
            inventory = Inventory.objects.create(
                vendor_offer=offer,
                vendor=vendor,
                quantity_on_hand=initial_qty,
                quantity_reserved=0,
                low_stock_threshold=low_stock_threshold,
            )
            if initial_qty > 0:
                StockMovement.objects.create(
                    inventory=inventory,
                    vendor=vendor,
                    movement_type=StockMovementType.RESTOCK,
                    quantity_delta=initial_qty,
                    quantity_after_on_hand=initial_qty,
                    quantity_after_reserved=0,
                    reference_type="offer_init",
                    reference_id=str(offer.public_id),
                    actor=actor,
                    note="Initial offer stock",
                )
            record_audit_log(
                actor=actor,
                action="catalog.offer_created",
                target_type="vendor_offer",
                target_id=offer.public_id,
                changes={
                    "vendor": vendor.slug,
                    "vendor_sku": offer.vendor_sku,
                    "price": str(offer.price),
                    "status": offer.status,
                },
                request=request,
            )
    except IntegrityError as exc:
        raise CatalogServiceError(
            "Offer conflicts with an existing vendor SKU or product variant offer.",
            code="offer_conflict",
            status_code=409,
        ) from exc

    return _get_offer_with_inventory(vendor, offer.public_id)


def update_vendor_offer(*, vendor, actor, offer_uuid, data, request=None):
    """Update a vendor-owned offer, rejecting activation while platform-suspended."""
    with transaction.atomic():
        offer = (
            VendorOffer.objects.select_for_update(of=("self",))
            .select_related("product_variant__product", "inventory")
            .filter(vendor=vendor, public_id=offer_uuid)
            .first()
        )
        if offer is None:
            raise CatalogServiceError(
                "Vendor offer not found.", code="offer_not_found", status_code=404
            )

        if "status" in data:
            next_status = data["status"]
            if next_status == OfferStatus.SUSPENDED:
                raise CatalogServiceError(
                    "Vendors cannot directly assign 'suspended' status.",
                    code="invalid_offer_status",
                    status_code=400,
                    field="status",
                )
            if (
                next_status == OfferStatus.ACTIVE
                and offer.moderation_status != OfferModerationStatus.APPROVED
            ):
                raise CatalogServiceError(
                    f"Offer cannot be activated while moderation is '{offer.moderation_status}'.",
                    code="offer_moderation_blocked",
                    status_code=403,
                )
            if next_status == OfferStatus.ACTIVE:
                _ensure_variant_eligible_for_offer(offer.product_variant)

        next_price = data.get("price", offer.price)
        next_mrp = (
            data["compare_at_price"]
            if "compare_at_price" in data
            else offer.compare_at_price
        )
        next_handling = data.get("handling_time_days", offer.handling_time_days)
        next_min = data.get("min_order_qty", offer.min_order_qty)
        next_max = data["max_order_qty"] if "max_order_qty" in data else offer.max_order_qty
        _validate_offer_commercial_terms(
            price=next_price,
            compare_at_price=next_mrp,
            handling_time_days=next_handling,
            min_order_qty=next_min,
            max_order_qty=next_max,
        )

        if "vendor_sku" in data:
            cleaned_sku = data["vendor_sku"].strip()
            if (
                VendorOffer.objects.filter(vendor=vendor, vendor_sku=cleaned_sku)
                .exclude(pk=offer.pk)
                .exists()
            ):
                raise CatalogServiceError(
                    f"Vendor SKU '{cleaned_sku}' already exists for this vendor.",
                    code="duplicate_vendor_sku",
                    status_code=409,
                    field="vendor_sku",
                )
            data["vendor_sku"] = cleaned_sku

        updated = []
        for field in (
            "vendor_sku",
            "price",
            "compare_at_price",
            "currency",
            "handling_time_days",
            "min_order_qty",
            "max_order_qty",
            "status",
        ):
            if field in data:
                setattr(offer, field, data[field])
                updated.append(field)

        if updated:
            offer.save(update_fields=[*updated, "updated_at"])
            record_audit_log(
                actor=actor,
                action="catalog.offer_updated",
                target_type="vendor_offer",
                target_id=offer.public_id,
                changes={"vendor": vendor.slug, "updated": updated},
                request=request,
            )
    return _get_offer_with_inventory(vendor, offer_uuid)


def archive_vendor_offer(*, vendor, actor, offer_uuid, request=None):
    """Archive a vendor-owned offer cleanly (preserving stock/order referential integrity)."""
    with transaction.atomic():
        offer = (
            VendorOffer.objects.select_for_update()
            .filter(vendor=vendor, public_id=offer_uuid)
            .first()
        )
        if offer is None:
            raise CatalogServiceError(
                "Vendor offer not found.", code="offer_not_found", status_code=404
            )
        offer.status = OfferStatus.ARCHIVED
        offer.save(update_fields=["status", "updated_at"])
        record_audit_log(
            actor=actor,
            action="catalog.offer_archived",
            target_type="vendor_offer",
            target_id=offer.public_id,
            changes={"vendor": vendor.slug},
            request=request,
        )
    return _get_offer_with_inventory(vendor, offer_uuid)


def adjust_vendor_inventory(
    *,
    vendor,
    actor,
    offer_uuid,
    operation,
    quantity=0,
    low_stock_threshold=None,
    note="",
    request=None,
):
    """Atomically adjust Inventory on hand with pessimistic locking and immutable ledger logging."""
    with transaction.atomic():
        inventory = (
            Inventory.objects.select_for_update(of=("self",))
            .select_related("vendor_offer")
            .filter(vendor=vendor, vendor_offer__public_id=offer_uuid)
            .first()
        )
        if inventory is None:
            raise CatalogServiceError(
                "Inventory record for this offer was not found.",
                code="inventory_not_found",
                status_code=404,
            )

        old_hand = inventory.quantity_on_hand
        old_available = inventory.quantity_available
        qty = int(quantity)

        if operation == "restock":
            if qty <= 0:
                raise CatalogServiceError(
                    "Restock quantity must be greater than zero.",
                    code="invalid_quantity",
                    status_code=400,
                    field="quantity",
                )
            new_hand = old_hand + qty
            movement_type = StockMovementType.RESTOCK
        elif operation == "adjustment":
            if qty == 0 and low_stock_threshold is None:
                raise CatalogServiceError(
                    "Adjustment quantity cannot be zero unless updating low_stock_threshold.",
                    code="invalid_quantity",
                    status_code=400,
                    field="quantity",
                )
            new_hand = old_hand + qty
            movement_type = StockMovementType.ADJUSTMENT
        elif operation == "set_on_hand":
            if qty < 0:
                raise CatalogServiceError(
                    "quantity_on_hand cannot be negative.",
                    code="invalid_quantity",
                    status_code=400,
                    field="quantity",
                )
            new_hand = qty
            movement_type = StockMovementType.ADJUSTMENT
        else:
            raise CatalogServiceError(
                f"Unsupported inventory operation '{operation}'.",
                code="invalid_inventory_operation",
                status_code=400,
                field="operation",
            )

        if new_hand < inventory.quantity_reserved:
            raise CatalogServiceError(
                (
                    f"Cannot reduce on-hand stock to {new_hand} below "
                    f"{inventory.quantity_reserved} reserved units."
                ),
                code="insufficient_unreserved_stock",
                status_code=400,
                field="quantity",
            )

        delta = new_hand - old_hand
        inventory.quantity_on_hand = new_hand
        if low_stock_threshold is not None:
            if int(low_stock_threshold) < 0:
                raise CatalogServiceError(
                    "low_stock_threshold cannot be negative.",
                    code="invalid_threshold",
                    status_code=400,
                    field="low_stock_threshold",
                )
            inventory.low_stock_threshold = int(low_stock_threshold)
        inventory.save()

        if delta != 0:
            StockMovement.objects.create(
                inventory=inventory,
                vendor=vendor,
                movement_type=movement_type,
                quantity_delta=delta,
                quantity_after_on_hand=inventory.quantity_on_hand,
                quantity_after_reserved=inventory.quantity_reserved,
                reference_type="vendor_adjustment",
                reference_id=str(inventory.vendor_offer.public_id),
                actor=actor,
                note=(note or "").strip(),
            )

        new_available = inventory.quantity_available
        crossed_into_low_stock = (
            new_available <= inventory.low_stock_threshold
            and (old_available > inventory.low_stock_threshold or delta < 0)
        )
        if crossed_into_low_stock:
            emit_low_stock_alert(inventory.id)

        record_audit_log(
            actor=actor,
            action="catalog.inventory_updated",
            target_type="inventory",
            target_id=inventory.public_id,
            changes={
                "vendor_sku": inventory.vendor_offer.vendor_sku,
                "operation": operation,
                "delta": delta,
                "quantity_on_hand": inventory.quantity_on_hand,
                "low_stock_threshold": inventory.low_stock_threshold,
            },
            request=request,
        )
    return Inventory.objects.select_related("vendor_offer", "vendor").get(pk=inventory.pk)


def reserve_inventory_batch(items, *, actor=None, reference_type="", reference_id=""):
    """
    Atomically reserve stock across one or more VendorOffers with deadlock-safe lock ordering.

    Intended as the catalog boundary contract for Phase 3/4 checkout (`select_for_update`).
    `items` is a list of dicts: `{"vendor_offer_id": int, "quantity": int}`.
    """
    if not items:
        return []

    aggregated = {}
    for entry in items:
        oid = int(entry["vendor_offer_id"])
        qty = int(entry["quantity"])
        if qty <= 0:
            raise CatalogServiceError(
                "Reservation quantity must be positive.",
                code="invalid_quantity",
                status_code=400,
            )
        aggregated[oid] = aggregated.get(oid, 0) + qty

    sorted_offer_ids = sorted(aggregated.keys())
    with transaction.atomic():
        inventories = list(
            Inventory.objects.select_for_update(of=("self",))
            .select_related("vendor_offer__vendor", "vendor_offer__product_variant__product")
            .filter(vendor_offer_id__in=sorted_offer_ids)
            .order_by("id")
        )
        inv_by_offer = {inv.vendor_offer_id: inv for inv in inventories}
        if len(inv_by_offer) != len(sorted_offer_ids):
            raise CatalogServiceError(
                "One or more vendor offers do not have inventory records.",
                code="inventory_not_found",
                status_code=404,
            )

        movements = []
        low_stock_ids = []
        for oid in sorted_offer_ids:
            inv = inv_by_offer[oid]
            qty = aggregated[oid]
            offer = inv.vendor_offer
            variant = offer.product_variant
            product = variant.product

            if (
                offer.status != OfferStatus.ACTIVE
                or offer.moderation_status != OfferModerationStatus.APPROVED
                or offer.vendor.status != VendorStatus.APPROVED
                or not variant.is_active
                or product.moderation_status != ModerationStatus.APPROVED
                or not product.is_active
            ):
                raise CatalogServiceError(
                    f"Offer '{offer.vendor_sku}' is not currently eligible for purchase.",
                    code="offer_unavailable",
                    status_code=409,
                )

            if qty < offer.min_order_qty or (
                offer.max_order_qty is not None and qty > offer.max_order_qty
            ):
                raise CatalogServiceError(
                    f"Requested quantity for '{offer.vendor_sku}' violates order limits.",
                    code="order_qty_limit_exceeded",
                    status_code=400,
                )

            old_avail = inv.quantity_available
            if old_avail < qty:
                raise CatalogServiceError(
                    (
                        f"Insufficient available stock for '{offer.vendor_sku}': "
                        f"requested {qty}, available {old_avail}."
                    ),
                    code="insufficient_stock",
                    status_code=409,
                )

            inv.quantity_reserved += qty
            inv.save(update_fields=["quantity_reserved", "updated_at"])
            movements.append(
                StockMovement(
                    inventory=inv,
                    vendor=inv.vendor,
                    movement_type=StockMovementType.RESERVE,
                    quantity_delta=-qty,
                    quantity_after_on_hand=inv.quantity_on_hand,
                    quantity_after_reserved=inv.quantity_reserved,
                    reference_type=reference_type,
                    reference_id=str(reference_id),
                    actor=actor,
                    note="Stock reserved",
                )
            )
            if (
                old_avail > inv.low_stock_threshold
                and inv.quantity_available <= inv.low_stock_threshold
            ):
                low_stock_ids.append(inv.id)

        StockMovement.objects.bulk_create(movements)
        for inv_id in low_stock_ids:
            emit_low_stock_alert(inv_id)
        return inventories


def release_reserved_inventory(items, *, actor=None, reference_type="", reference_id=""):
    """Atomically release previously reserved stock (e.g. cancellation or expiry)."""
    if not items:
        return []

    aggregated = {}
    for entry in items:
        oid = int(entry["vendor_offer_id"])
        qty = int(entry["quantity"])
        if qty <= 0:
            raise CatalogServiceError(
                "Release quantity must be positive.", code="invalid_quantity", status_code=400
            )
        aggregated[oid] = aggregated.get(oid, 0) + qty

    sorted_offer_ids = sorted(aggregated.keys())
    with transaction.atomic():
        inventories = list(
            Inventory.objects.select_for_update(of=("self",))
            .filter(vendor_offer_id__in=sorted_offer_ids)
            .order_by("id")
        )
        inv_by_offer = {inv.vendor_offer_id: inv for inv in inventories}
        movements = []
        for oid in sorted_offer_ids:
            inv = inv_by_offer.get(oid)
            if inv is None:
                raise CatalogServiceError(
                    "Inventory record not found.", code="inventory_not_found", status_code=404
                )
            qty = aggregated[oid]
            if inv.quantity_reserved < qty:
                raise CatalogServiceError(
                    "Cannot release more stock than currently reserved.",
                    code="invalid_release_quantity",
                    status_code=409,
                )
            inv.quantity_reserved -= qty
            inv.save(update_fields=["quantity_reserved", "updated_at"])
            movements.append(
                StockMovement(
                    inventory=inv,
                    vendor=inv.vendor,
                    movement_type=StockMovementType.RELEASE,
                    quantity_delta=qty,
                    quantity_after_on_hand=inv.quantity_on_hand,
                    quantity_after_reserved=inv.quantity_reserved,
                    reference_type=reference_type,
                    reference_id=str(reference_id),
                    actor=actor,
                    note="Reserved stock released",
                )
            )
        StockMovement.objects.bulk_create(movements)
        return inventories


def commit_reserved_inventory(items, *, actor=None, reference_type="", reference_id=""):
    """Atomically commit reserved stock on dispatch/fulfillment (decrements on_hand & reserved)."""
    if not items:
        return []

    aggregated = {}
    for entry in items:
        oid = int(entry["vendor_offer_id"])
        qty = int(entry["quantity"])
        if qty <= 0:
            raise CatalogServiceError(
                "Commit quantity must be positive.", code="invalid_quantity", status_code=400
            )
        aggregated[oid] = aggregated.get(oid, 0) + qty

    sorted_offer_ids = sorted(aggregated.keys())
    with transaction.atomic():
        inventories = list(
            Inventory.objects.select_for_update(of=("self",))
            .filter(vendor_offer_id__in=sorted_offer_ids)
            .order_by("id")
        )
        inv_by_offer = {inv.vendor_offer_id: inv for inv in inventories}
        movements = []
        for oid in sorted_offer_ids:
            inv = inv_by_offer.get(oid)
            if inv is None:
                raise CatalogServiceError(
                    "Inventory record not found.", code="inventory_not_found", status_code=404
                )
            qty = aggregated[oid]
            if inv.quantity_reserved < qty or inv.quantity_on_hand < qty:
                raise CatalogServiceError(
                    "Cannot commit stock exceeding reserved or on-hand quantities.",
                    code="invalid_commit_quantity",
                    status_code=409,
                )
            inv.quantity_reserved -= qty
            inv.quantity_on_hand -= qty
            inv.save(update_fields=["quantity_reserved", "quantity_on_hand", "updated_at"])
            movements.append(
                StockMovement(
                    inventory=inv,
                    vendor=inv.vendor,
                    movement_type=StockMovementType.COMMIT,
                    quantity_delta=-qty,
                    quantity_after_on_hand=inv.quantity_on_hand,
                    quantity_after_reserved=inv.quantity_reserved,
                    reference_type=reference_type,
                    reference_id=str(reference_id),
                    actor=actor,
                    note="Reserved stock committed",
                )
            )
        StockMovement.objects.bulk_create(movements)
        return inventories


def restock_returned_inventory(items, *, actor=None, reference_type="", reference_id=""):
    """Atomically return committed units back to Inventory on hand after return receipt."""
    if not items:
        return []

    aggregated = {}
    for entry in items:
        oid = int(entry["vendor_offer_id"])
        qty = int(entry["quantity"])
        if qty <= 0:
            raise CatalogServiceError(
                "Restock quantity must be positive.", code="invalid_quantity", status_code=400
            )
        aggregated[oid] = aggregated.get(oid, 0) + qty

    sorted_offer_ids = sorted(aggregated.keys())
    with transaction.atomic():
        inventories = list(
            Inventory.objects.select_for_update(of=("self",))
            .filter(vendor_offer_id__in=sorted_offer_ids)
            .order_by("id")
        )
        inv_by_offer = {inv.vendor_offer_id: inv for inv in inventories}
        movements = []
        for oid in sorted_offer_ids:
            inv = inv_by_offer.get(oid)
            if inv is None:
                continue
            qty = aggregated[oid]
            inv.quantity_on_hand += qty
            inv.save(update_fields=["quantity_on_hand", "updated_at"])
            movements.append(
                StockMovement(
                    inventory=inv,
                    vendor=inv.vendor,
                    movement_type=StockMovementType.RETURN_RESTOCK,
                    quantity_delta=qty,
                    quantity_after_on_hand=inv.quantity_on_hand,
                    quantity_after_reserved=inv.quantity_reserved,
                    reference_type=reference_type,
                    reference_id=str(reference_id),
                    actor=actor,
                    note="Returned item restocked",
                )
            )
        if movements:
            StockMovement.objects.bulk_create(movements)
        return inventories


def moderate_vendor_offer(*, admin_user, offer_uuid, action, reason="", request=None):
    """Platform-admin moderation for vendor offers (approve, suspend, reactivate)."""
    cleaned_reason = (reason or "").strip()
    with transaction.atomic():
        offer = (
            VendorOffer.objects.select_for_update(of=("self",))
            .select_related("vendor", "product_variant__product")
            .filter(public_id=offer_uuid)
            .first()
        )
        if offer is None:
            raise CatalogServiceError(
                "Vendor offer not found.", code="offer_not_found", status_code=404
            )

        from_status = offer.moderation_status
        now = timezone.now()
        if action in {"approve", "reactivate"}:
            _ensure_variant_eligible_for_offer(offer.product_variant)
            offer.moderation_status = OfferModerationStatus.APPROVED
            if offer.status == OfferStatus.SUSPENDED:
                offer.status = OfferStatus.ACTIVE
            offer.moderation_note = cleaned_reason
            offer.moderated_by = admin_user
            offer.moderated_at = now
            offer.save(
                update_fields=[
                    "moderation_status",
                    "status",
                    "moderation_note",
                    "moderated_by",
                    "moderated_at",
                    "updated_at",
                ]
            )
            log_action = "offer_approved" if action == "approve" else "offer_reactivated"
        elif action == "suspend":
            if not cleaned_reason:
                raise CatalogServiceError(
                    "A suspension reason is required.",
                    code="reason_required",
                    status_code=400,
                    field="reason",
                )
            offer.moderation_status = OfferModerationStatus.SUSPENDED
            offer.status = OfferStatus.SUSPENDED
            offer.moderation_note = cleaned_reason
            offer.moderated_by = admin_user
            offer.moderated_at = now
            offer.save(
                update_fields=[
                    "moderation_status",
                    "status",
                    "moderation_note",
                    "moderated_by",
                    "moderated_at",
                    "updated_at",
                ]
            )
            log_action = "offer_suspended"
            notify_vendor_members_by_permission(
                vendor=offer.vendor,
                permission_code="vendor.products.manage",
                notification_type="offer_moderated",
                title=f"Offer suspended: {offer.vendor_sku}",
                message=f"Your offer '{offer.vendor_sku}' was suspended: {cleaned_reason}",
                payload={
                    "vendor_offer_public_id": str(offer.public_id),
                    "reason": cleaned_reason,
                },
            )
        else:
            raise CatalogServiceError(
                f"Unsupported offer moderation action '{action}'.",
                code="invalid_moderation_action",
                status_code=400,
                field="action",
            )

        CatalogModerationLog.objects.create(
            target_type="vendor_offer",
            vendor_offer=offer,
            actor=admin_user,
            from_status=from_status,
            to_status=offer.moderation_status,
            action=log_action,
            reason=cleaned_reason,
        )
        record_audit_log(
            actor=admin_user,
            action=f"catalog.{log_action}",
            target_type="vendor_offer",
            target_id=offer.public_id,
            changes={"from_status": from_status, "to_status": offer.moderation_status},
            request=request,
        )
    return VendorOffer.objects.select_related(
        "vendor", "product_variant__product", "inventory"
    ).get(pk=offer.pk)


def resolve_variant_by_uuid(variant_uuid):
    """Helper used by serializers/views to look up a canonical ProductVariant."""
    return ProductVariant.objects.select_related("product").filter(public_id=variant_uuid).first()
