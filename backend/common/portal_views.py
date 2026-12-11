"""Thin DRF views for portal discovery, context selection, and vendor switching."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .portal_serializers import PortalSelectSerializer, VendorContextSelectSerializer
from .portals import (
    PortalContextError,
    clear_portal_context,
    get_available_portals,
    get_available_vendors,
    resolve_portal_context,
    select_portal_context,
    select_vendor_context,
)


def _portal_error_response(exc):
    return Response(
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": {},
            }
        },
        status=exc.status_code,
    )


class PortalListView(APIView):
    """Return available portal contexts entitled to the authenticated user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        portals = get_available_portals(request.user, language=request.LANGUAGE_CODE)
        return Response({"portals": portals}, status=status.HTTP_200_OK)


class PortalSelectView(APIView):
    """Validate and store the requested portal context in the server-side session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PortalSelectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            context = select_portal_context(
                request,
                portal=serializer.validated_data["portal"],
                vendor_public_id=serializer.validated_data.get("vendor_public_id"),
                language=request.LANGUAGE_CODE,
            )
        except PortalContextError as exc:
            return _portal_error_response(exc)

        return Response(context, status=status.HTTP_200_OK)


class PortalCurrentView(APIView):
    """Return the currently active portal context after live database revalidation."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            context = resolve_portal_context(request, language=request.LANGUAGE_CODE)
        except PortalContextError as exc:
            return _portal_error_response(exc)

        return Response(context, status=status.HTTP_200_OK)


class PortalClearView(APIView):
    """Clear the active portal context from the server-side session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        context = clear_portal_context(request)
        return Response(context, status=status.HTTP_200_OK)


class PortalVendorListView(APIView):
    """Return approved active vendor organizations belonging to the authenticated user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        vendors = get_available_vendors(request.user, language=request.LANGUAGE_CODE)
        return Response({"results": vendors}, status=status.HTTP_200_OK)


class PortalVendorSelectView(APIView):
    """Select or switch the active vendor context in the server-side session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = VendorContextSelectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            context = select_vendor_context(
                request,
                vendor_public_id=serializer.validated_data["vendor_public_id"],
                language=request.LANGUAGE_CODE,
            )
        except PortalContextError as exc:
            return _portal_error_response(exc)

        return Response(context, status=status.HTTP_200_OK)
