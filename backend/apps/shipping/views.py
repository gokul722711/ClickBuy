"""Thin R-08 vendor-scoped shipping & manual tracking views."""

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import HasPlatformPermission, IsVendorMemberWithPermission

from .selectors import (
    get_vendor_shipment,
    get_vendor_shipping_profile,
    list_admin_shipments,
    list_vendor_shipment_events,
    list_vendor_shipments,
)
from .serializers import (
    ShipmentCreateSerializer,
    ShipmentEventCreateSerializer,
    ShipmentEventSerializer,
    ShipmentSerializer,
    ShipmentUpdateSerializer,
    VendorShippingProfileSerializer,
)
from .services import (
    ShippingServiceError,
    create_shipment,
    record_shipment_event,
    update_shipment_details,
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
        params = self.request.query_params
        return list_vendor_shipments(
            self.request.vendor,
            vendor_order_uuid=params.get("vendor_order"),
            status_filter=params.get("status"),
            carrier_name=params.get("carrier_name"),
            tracking_number=params.get("tracking_number"),
            query=params.get("q"),
            created_after=params.get("created_after"),
            created_before=params.get("created_before"),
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

    def patch(self, request, vendor_uuid, shipment_uuid):
        serializer = ShipmentUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            shipment = update_shipment_details(
                vendor=request.vendor,
                actor=request.user,
                shipment_uuid=shipment_uuid,
                data=serializer.validated_data,
                request=request,
            )
        except ShippingServiceError as exc:
            return _shipping_error_response(exc)
        shipment = get_vendor_shipment(request.vendor, shipment.public_id)
        return Response(ShipmentSerializer(shipment).data, status=status.HTTP_200_OK)


class VendorShipmentEventCreateView(APIView):
    """List chronological tracking events or record a manual checkpoint on a vendor Shipment."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def get(self, request, vendor_uuid, shipment_uuid):
        events = list_vendor_shipment_events(request.vendor, shipment_uuid)
        if events is None:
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
        return Response(
            {"results": ShipmentEventSerializer(events, many=True).data},
            status=status.HTTP_200_OK,
        )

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


class AdminShipmentListView(generics.ListAPIView):
    """List and filter shipments across all vendors for platform administration."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.view"
    serializer_class = ShipmentSerializer

    def get_queryset(self):
        params = self.request.query_params
        return list_admin_shipments(
            status_filter=params.get("status"),
            carrier_name=params.get("carrier_name"),
            tracking_number=params.get("tracking_number"),
            query=params.get("q"),
            created_after=params.get("created_after"),
            created_before=params.get("created_before"),
        )
