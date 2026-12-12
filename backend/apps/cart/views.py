"""Thin DRF views for guest session and authenticated multi-vendor shopping carts."""

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsCustomerUser

from .selectors import evaluate_cart_summary, get_active_cart_for_request
from .serializers import CartItemAddSerializer, CartItemUpdateSerializer, CartValidateSerializer
from .services import (
    CartServiceError,
    add_item_to_cart,
    merge_guest_cart_into_user_cart,
    remove_cart_item,
    update_cart_item,
    validate_cart_and_sync_prices,
)


def _cart_error_response(exc):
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


class CartDetailView(APIView):
    """Retrieve guest session or authenticated customer cart grouped by vendor."""

    permission_classes = [AllowAny]

    def get(self, request):
        cart = get_active_cart_for_request(request)
        summary = evaluate_cart_summary(cart, language=request.LANGUAGE_CODE)
        return Response(summary, status=status.HTTP_200_OK)


class CartItemAddView(APIView):
    """Add a VendorOffer line to the active guest session or customer cart."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CartItemAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            summary = add_item_to_cart(
                request=request,
                vendor_offer_uuid=serializer.validated_data["vendor_offer_public_id"],
                quantity=serializer.validated_data["quantity"],
                language=request.LANGUAGE_CODE,
            )
        except CartServiceError as exc:
            return _cart_error_response(exc)
        return Response(summary, status=status.HTTP_201_CREATED)


class CartItemDetailView(APIView):
    """Update quantity or remove a line item strictly owned by the caller's cart."""

    permission_classes = [AllowAny]

    def patch(self, request, item_uuid):
        serializer = CartItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            summary = update_cart_item(
                request=request,
                item_uuid=item_uuid,
                quantity=serializer.validated_data["quantity"],
                language=request.LANGUAGE_CODE,
            )
        except CartServiceError as exc:
            return _cart_error_response(exc)
        return Response(summary, status=status.HTTP_200_OK)

    def delete(self, request, item_uuid):
        try:
            summary = remove_cart_item(
                request=request,
                item_uuid=item_uuid,
                language=request.LANGUAGE_CODE,
            )
        except CartServiceError as exc:
            return _cart_error_response(exc)
        return Response(summary, status=status.HTTP_200_OK)


class CartValidateView(APIView):
    """Revalidate offer status, stock availability, and live prices before checkout."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CartValidateSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        summary = validate_cart_and_sync_prices(
            request=request,
            sync_prices=serializer.validated_data["sync_prices"],
            language=request.LANGUAGE_CODE,
        )
        return Response(summary, status=status.HTTP_200_OK)


class CartMergeView(APIView):
    """Explicit idempotent endpoint to merge a guest session cart into customer cart."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.cart.manage"

    def post(self, request):
        result = merge_guest_cart_into_user_cart(
            request=request,
            user=request.user,
            language=request.LANGUAGE_CODE,
        )
        return Response(result, status=status.HTTP_200_OK)
