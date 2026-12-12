"""Thin DRF views for vendor offers, inventory, stock ledger, and offer moderation."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from common.models import Notification
from common.permissions import HasPlatformPermission, IsVendorMemberWithPermission

from .offer_serializers import (
    AdminOfferModerateSerializer,
    InventoryAdjustSerializer,
    InventoryReadSerializer,
    StockMovementSerializer,
    VendorNotificationSerializer,
    VendorOfferCreateSerializer,
    VendorOfferReadSerializer,
    VendorOfferUpdateSerializer,
)
from .offer_services import (
    adjust_vendor_inventory,
    archive_vendor_offer,
    create_vendor_offer,
    moderate_vendor_offer,
    update_vendor_offer,
)
from .selectors import (
    get_vendor_offer,
    list_admin_offers,
    list_vendor_inventory,
    list_vendor_offers,
    list_vendor_stock_movements,
)
from .services import CatalogServiceError


def _service_error_response(exc):
    return Response(
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
        status=exc.status_code,
    )


def _paginate(view, request, queryset, serializer_cls):
    paginator = api_settings.DEFAULT_PAGINATION_CLASS()
    page = paginator.paginate_queryset(queryset, request, view=view)
    serializer = serializer_cls(page if page is not None else queryset, many=True)
    if page is not None:
        return paginator.get_paginated_response(serializer.data)
    return Response({"results": serializer.data}, status=status.HTTP_200_OK)


class VendorOfferListCreateView(APIView):
    """List vendor's offers or attach an offer to an approved canonical ProductVariant."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid):
        qs = list_vendor_offers(
            request.vendor,
            status_filter=request.query_params.get("status"),
            moderation_filter=request.query_params.get("moderation_status"),
        )
        return _paginate(self, request, qs, VendorOfferReadSerializer)

    def post(self, request, vendor_uuid):
        serializer = VendorOfferCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        data["product_variant"] = data.pop("product_variant_public_id")
        try:
            offer = create_vendor_offer(
                vendor=request.vendor, actor=request.user, data=data, request=request
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorOfferReadSerializer(offer).data, status=status.HTTP_201_CREATED)


class VendorOfferDetailView(APIView):
    """Retrieve, update, or archive a vendor-owned offer."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.products.manage"

    def get(self, request, vendor_uuid, offer_uuid):
        offer = get_vendor_offer(request.vendor, offer_uuid)
        if offer is None:
            return Response(
                {
                    "error": {
                        "code": "offer_not_found",
                        "message": "Vendor offer not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(VendorOfferReadSerializer(offer).data, status=status.HTTP_200_OK)

    def patch(self, request, vendor_uuid, offer_uuid):
        serializer = VendorOfferUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            offer = update_vendor_offer(
                vendor=request.vendor,
                actor=request.user,
                offer_uuid=offer_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorOfferReadSerializer(offer).data, status=status.HTTP_200_OK)

    def delete(self, request, vendor_uuid, offer_uuid):
        try:
            offer = archive_vendor_offer(
                vendor=request.vendor,
                actor=request.user,
                offer_uuid=offer_uuid,
                request=request,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorOfferReadSerializer(offer).data, status=status.HTTP_200_OK)


class VendorInventoryListView(APIView):
    """List inventory levels and low-stock flags strictly scoped to the vendor."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.inventory.manage"

    def get(self, request, vendor_uuid):
        low_only = request.query_params.get("low_stock", "").lower() == "true"
        qs = list_vendor_inventory(request.vendor, low_stock_only=low_only)
        return _paginate(self, request, qs, InventoryReadSerializer)


class VendorInventoryAdjustView(APIView):
    """Atomically adjust offer inventory and emit immutable StockMovement / low-stock alerts."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.inventory.manage"

    def post(self, request, vendor_uuid, offer_uuid):
        serializer = InventoryAdjustSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            inventory = adjust_vendor_inventory(
                vendor=request.vendor,
                actor=request.user,
                offer_uuid=offer_uuid,
                request=request,
                **serializer.validated_data,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(InventoryReadSerializer(inventory).data, status=status.HTTP_200_OK)


class VendorStockMovementListView(APIView):
    """List immutable StockMovement ledger for one vendor offer."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.inventory.manage"

    def get(self, request, vendor_uuid, offer_uuid):
        offer = get_vendor_offer(request.vendor, offer_uuid)
        if offer is None:
            return Response(
                {
                    "error": {
                        "code": "offer_not_found",
                        "message": "Vendor offer not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        qs = list_vendor_stock_movements(request.vendor, offer_uuid)
        return _paginate(self, request, qs, StockMovementSerializer)


class VendorNotificationListView(APIView):
    """List vendor-scoped notifications (e.g. low-stock & moderation alerts) for the member."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]

    def get(self, request, vendor_uuid):
        qs = Notification.objects.filter(
            vendor=request.vendor, user=request.user
        ).order_by("-created_at", "-id")
        return _paginate(self, request, qs, VendorNotificationSerializer)


class AdminOfferListView(APIView):
    """List marketplace vendor offers for platform moderation (platform.catalog.moderate)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.moderate"

    def get(self, request):
        qs = list_admin_offers(
            status_filter=request.query_params.get("status"),
            moderation_filter=request.query_params.get("moderation_status"),
            vendor_uuid=request.query_params.get("vendor"),
        )
        return _paginate(self, request, qs, VendorOfferReadSerializer)


class AdminOfferModerateView(APIView):
    """Approve, suspend, or reactivate a VendorOffer (platform.catalog.moderate)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.catalog.moderate"

    def post(self, request, offer_uuid):
        serializer = AdminOfferModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            offer = moderate_vendor_offer(
                admin_user=request.user,
                offer_uuid=offer_uuid,
                request=request,
                **serializer.validated_data,
            )
        except CatalogServiceError as exc:
            return _service_error_response(exc)
        return Response(VendorOfferReadSerializer(offer).data, status=status.HTTP_200_OK)
