"""Thin DRF views for authenticated checkout validation and idempotent submission."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsCustomerUser

from .models import CheckoutStatus
from .serializers import (
    CheckoutExecuteSerializer,
    CheckoutSubmissionSerializer,
    CheckoutValidateSerializer,
)
from .services import CheckoutServiceError, execute_checkout, validate_checkout


def _checkout_error_response(exc):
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


class CheckoutValidateView(APIView):
    """Revalidate address, cart, offers, and inventory and return authoritative totals."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.cart.manage"

    def post(self, request):
        serializer = CheckoutValidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            summary = validate_checkout(
                user=request.user,
                shipping_address_uuid=serializer.validated_data["shipping_address_public_id"],
                payment_method=serializer.validated_data["payment_method"],
                language=request.LANGUAGE_CODE,
            )
        except CheckoutServiceError as exc:
            return _checkout_error_response(exc)
        return Response(summary, status=status.HTTP_200_OK)


class CheckoutExecuteView(APIView):
    """Execute idempotent checkout reserving stock across vendors (no guest checkout)."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.cart.manage"

    def post(self, request):
        serializer = CheckoutExecuteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        header_key = request.headers.get("Idempotency-Key", "")
        idem_key = (
            header_key.strip()
            or serializer.validated_data.get("idempotency_key", "").strip()
        )
        try:
            submission, created = execute_checkout(
                user=request.user,
                shipping_address_uuid=serializer.validated_data["shipping_address_public_id"],
                idempotency_key=idem_key,
                payment_method=serializer.validated_data["payment_method"],
                simulate_outcome=serializer.validated_data["simulate_outcome"],
                language=request.LANGUAGE_CODE,
                request=request,
            )
        except CheckoutServiceError as exc:
            return _checkout_error_response(exc)

        data = CheckoutSubmissionSerializer(submission).data
        data["idempotent_replay"] = not created
        if submission.status == CheckoutStatus.FAILED:
            return Response(data, status=status.HTTP_402_PAYMENT_REQUIRED)
        http_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(data, status=http_status)
