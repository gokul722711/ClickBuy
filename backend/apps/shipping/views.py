"""Thin R-08 vendor-scoped shipping & manual tracking views."""

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsVendorMemberWithPermission

from .selectors import get_vendor_shipment, get_vendor_shipping_profile, list_vendor_shipments
from .serializers import (
    ShipmentCreateSerializer,
    ShipmentEventCreateSerializer,
    ShipmentEventSerializer,
    ShipmentSerializer,
    VendorShippingProfileSerializer,
)
from .services import (
    ShippingServiceError,
    create_shipment,
    record_shipment_event,
    upsert_vendor_shipping_profile,
)


def _shipping_error_response(exc):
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


class VendorShippingProfileView(APIView):
    """Retrieve or update the vendor's configured shipping profile defaults."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.profile.manage"

    def get(self, request, vendor_uuid):
        profile = get_vendor_shipping_profile(request.vendor)
        if profile is None:
            return Response(
                {
                    "vendor_public_id": str(request.vendor.public_id),
                    "default_carrier_name": "",
                    "handling_time_days": 2,
                    "estimated_delivery_min_days": 3,
                    "estimated_delivery_max_days": 7,
                    "shipping_origin_city": "",
                    "shipping_origin_state": "",
                    "shipping_origin_postal_code": "",
                    "shipping_origin_country": "IN",
                    "support_email": "",
                    "support_phone": "",
                    "shipping_instructions": "",
                    "is_active": True,
                },
                status=status.HTTP_200_OK,
            )
        return Response(VendorShippingProfileSerializer(profile).data, status=status.HTTP_200_OK)

    def put(self, request, vendor_uuid):
        return self._save(request, partial=False)

    def patch(self, request, vendor_uuid):
        return self._save(request, partial=True)

    def _save(self, request, *, partial):
        existing = get_vendor_shipping_profile(request.vendor)
        serializer = VendorShippingProfileSerializer(
            instance=existing,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        try:
            profile = upsert_vendor_shipping_profile(
                vendor=request.vendor,
                actor=request.user,
                data=serializer.validated_data,
                request=request,
            )
        except ShippingServiceError as exc:
            return _shipping_error_response(exc)
        return Response(VendorShippingProfileSerializer(profile).data, status=status.HTTP_200_OK)


class VendorShipmentListView(generics.ListAPIView):
    """List Shipments strictly belonging to the authorized vendor."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"
    serializer_class = ShipmentSerializer

    def get_queryset(self):
        return list_vendor_shipments(
            self.request.vendor,
            vendor_order_uuid=self.request.query_params.get("vendor_order"),
            status_filter=self.request.query_params.get("status"),
        )


class VendorOrderShipmentCreateView(APIView):
    """Dispatch a vendor sub-order by creating a Shipment and committing reserved stock."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def post(self, request, vendor_uuid, vendor_order_uuid):
        serializer = ShipmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            shipment = create_shipment(
                vendor=request.vendor,
                actor=request.user,
                vendor_order_uuid=vendor_order_uuid,
                request=request,
                **serializer.validated_data,
            )
        except ShippingServiceError as exc:
            return _shipping_error_response(exc)
        return Response(ShipmentSerializer(shipment).data, status=status.HTTP_201_CREATED)


class VendorShipmentDetailView(APIView):
    """Retrieve a single vendor Shipment and its manual tracking history."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def get(self, request, vendor_uuid, shipment_uuid):
        shipment = get_vendor_shipment(request.vendor, shipment_uuid)
        if shipment is None:
            return Response(
                {
                    "error": {
                        "code": "shipment_not_found",
                        "message": "Shipment not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ShipmentSerializer(shipment).data, status=status.HTTP_200_OK)


class VendorShipmentEventCreateView(APIView):
    """Record a manual tracking checkpoint (marking sub-order DELIVERED on delivered event)."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def post(self, request, vendor_uuid, shipment_uuid):
        serializer = ShipmentEventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            shipment, event = record_shipment_event(
                vendor=request.vendor,
                actor=request.user,
                shipment_uuid=shipment_uuid,
                request=request,
                **serializer.validated_data,
            )
        except ShippingServiceError as exc:
            return _shipping_error_response(exc)
        return Response(
            {
                "shipment": ShipmentSerializer(shipment).data,
                "event": ShipmentEventSerializer(event).data,
            },
            status=status.HTTP_201_CREATED,
        )
