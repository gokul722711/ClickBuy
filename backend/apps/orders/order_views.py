"""Thin DRF views for Customer, Vendor (R-08), and Platform-Admin order, return & refund APIs."""

from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shipping.selectors import list_customer_order_shipments
from apps.shipping.serializers import ShipmentSerializer
from common.permissions import (
    HasPlatformPermission,
    IsCustomerUser,
    IsVendorMemberWithPermission,
)

from .lifecycle import OrderServiceError
from .models import PaymentAttemptStatus, RefundStatus
from .order_serializers import (
    AdminOrderDetailSerializer,
    AdminRefundCreateSerializer,
    CancelReasonSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    PaymentAttemptSerializer,
    PaymentRetrySerializer,
    RefundRecordSerializer,
    ReturnDecisionSerializer,
    ReturnReceiveSerializer,
    ReturnRequestCreateSerializer,
    ReturnRequestSerializer,
    VendorOrderDetailSerializer,
    VendorOrderSerializer,
    VendorOrderTransitionSerializer,
)
from .order_services import (
    cancel_customer_order,
    cancel_vendor_order,
    create_return_request,
    create_simulated_refund,
    decide_return_request,
    mark_return_received,
    retry_order_payment,
    transition_vendor_order_status,
)
from .selectors import (
    get_admin_order,
    get_admin_return,
    get_customer_order,
    get_customer_return,
    get_vendor_return,
    get_vendor_sub_order,
    list_admin_orders,
    list_admin_refunds,
    list_admin_returns,
    list_customer_orders,
    list_customer_returns,
    list_vendor_returns,
    list_vendor_sub_orders,
)


def _order_error_response(exc):
    return Response(
        {"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        status=exc.status_code,
    )


def _resolve_idempotency_key(request, serializer_data):
    header_key = (request.headers.get("Idempotency-Key") or "").strip()
    body_key = (serializer_data.get("idempotency_key") or "").strip()
    return header_key or body_key


# ---------------------------------------------------------------------------
# Customer Order, Payment Retry, Cancellation & Return Endpoints
# ---------------------------------------------------------------------------


class CustomerOrderListView(generics.ListAPIView):
    """List parent orders belonging exclusively to the authenticated customer."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"
    serializer_class = OrderListSerializer

    def get_queryset(self):
        return list_customer_orders(
            self.request.user,
            status_filter=self.request.query_params.get("status"),
        )


class CustomerOrderDetailView(APIView):
    """Retrieve full parent order details including vendor sub-orders, shipments, and refunds."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"

    def get(self, request, order_uuid):
        order = get_customer_order(request.user, order_uuid)
        if order is None:
            return Response(
                {
                    "error": {
                        "code": "order_not_found",
                        "message": "Order not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(OrderDetailSerializer(order).data, status=status.HTTP_200_OK)


class CustomerOrderShipmentsView(APIView):
    """Retrieve all shipment tracking records across sub-orders for one customer order."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"

    def get(self, request, order_uuid):
        order = get_customer_order(request.user, order_uuid)
        if order is None:
            return Response(
                {
                    "error": {
                        "code": "order_not_found",
                        "message": "Order not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        shipments = list_customer_order_shipments(request.user, order_uuid)
        return Response(
            {
                "order_public_id": str(order.public_id),
                "shipments": ShipmentSerializer(shipments, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class CustomerPaymentRetryView(APIView):
    """Idempotently retry simulated payment for an unpaid pending parent order."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.cart.manage"

    def post(self, request, order_uuid):
        serializer = PaymentRetrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idem_key = _resolve_idempotency_key(request, serializer.validated_data)
        try:
            attempt, order, created = retry_order_payment(
                user=request.user,
                order_uuid=order_uuid,
                idempotency_key=idem_key,
                payment_method=serializer.validated_data["payment_method"],
                simulate_outcome=serializer.validated_data["simulate_outcome"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)

        payload = {
            "payment_attempt": PaymentAttemptSerializer(attempt).data,
            "order_public_id": str(order.public_id),
            "order_status": order.status,
            "payment_status": order.payment_status,
            "idempotent_replay": not created,
        }
        if attempt.status == PaymentAttemptStatus.FAILED:
            return Response(payload, status=status.HTTP_402_PAYMENT_REQUIRED)
        return Response(payload, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class CustomerOrderCancelView(APIView):
    """Cancel an entire customer order when all non-cancelled sub-orders are pre-dispatch."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"

    def post(self, request, order_uuid):
        serializer = CancelReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order = cancel_customer_order(
                user=request.user,
                order_uuid=order_uuid,
                reason=serializer.validated_data["reason"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        order = get_customer_order(request.user, order.public_id)
        return Response(OrderDetailSerializer(order).data, status=status.HTTP_200_OK)


class CustomerVendorOrderCancelView(APIView):
    """Cancel one pre-dispatch vendor sub-order belonging to the customer."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"

    def post(self, request, vendor_order_uuid):
        serializer = CancelReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            vo = cancel_vendor_order(
                actor=request.user,
                actor_role="customer",
                vendor_order_uuid=vendor_order_uuid,
                reason=serializer.validated_data["reason"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        return Response(VendorOrderDetailSerializer(vo).data, status=status.HTTP_200_OK)


class CustomerReturnCreateView(APIView):
    """Create a partial or full ReturnRequest for a delivered vendor sub-order."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"

    def post(self, request, vendor_order_uuid):
        serializer = ReturnRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rr = create_return_request(
                user=request.user,
                vendor_order_uuid=vendor_order_uuid,
                request=request,
                **serializer.validated_data,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        rr = get_customer_return(request.user, rr.public_id)
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_201_CREATED)


class CustomerReturnListView(generics.ListAPIView):
    """List ReturnRequests created by the authenticated customer."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"
    serializer_class = ReturnRequestSerializer

    def get_queryset(self):
        return list_customer_returns(
            self.request.user,
            status_filter=self.request.query_params.get("status"),
        )


class CustomerReturnDetailView(APIView):
    """Retrieve one ReturnRequest owned by the authenticated customer."""

    permission_classes = [IsAuthenticated, IsCustomerUser]
    required_customer_permission = "customer.orders.view"

    def get(self, request, return_uuid):
        rr = get_customer_return(request.user, return_uuid)
        if rr is None:
            return Response(
                {
                    "error": {
                        "code": "return_not_found",
                        "message": "Return request not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Vendor R-08 Sub-Order & Return Management Endpoints
# ---------------------------------------------------------------------------


class VendorOrderListView(generics.ListAPIView):
    """List VendorOrders scoped strictly to the authorized vendor organization (R-08)."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"
    serializer_class = VendorOrderSerializer

    def get_queryset(self):
        params = self.request.query_params
        status_filter = params.get("status") or params.get("fulfillment_status")
        return list_vendor_sub_orders(
            self.request.vendor,
            status_filter=status_filter,
            payment_status=params.get("payment_status"),
            delivery_status=params.get("delivery_status"),
            query=params.get("q"),
            created_after=params.get("created_after"),
            created_before=params.get("created_before"),
            sort=params.get("sort"),
        )


class VendorOrderDetailView(APIView):
    """Retrieve one VendorOrder strictly scoped to the authorized vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def get(self, request, vendor_uuid, vendor_order_uuid):
        vo = get_vendor_sub_order(request.vendor, vendor_order_uuid)
        if vo is None:
            return Response(
                {
                    "error": {
                        "code": "vendor_order_not_found",
                        "message": "Vendor sub-order not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(VendorOrderDetailSerializer(vo).data, status=status.HTTP_200_OK)


class VendorOrderTransitionView(APIView):
    """Transition a vendor sub-order through processing / packed stages."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def post(self, request, vendor_uuid, vendor_order_uuid):
        serializer = VendorOrderTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            vo = transition_vendor_order_status(
                vendor=request.vendor,
                actor=request.user,
                vendor_order_uuid=vendor_order_uuid,
                target_status=serializer.validated_data["status"],
                note=serializer.validated_data["note"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        vo = get_vendor_sub_order(request.vendor, vo.public_id)
        return Response(VendorOrderDetailSerializer(vo).data, status=status.HTTP_200_OK)


class VendorOrderCancelView(APIView):
    """Vendor pre-dispatch sub-order cancellation releasing reserved inventory."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.orders.manage"

    def post(self, request, vendor_uuid, vendor_order_uuid):
        serializer = CancelReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            vo = cancel_vendor_order(
                actor=request.user,
                actor_role="vendor",
                vendor=request.vendor,
                vendor_order_uuid=vendor_order_uuid,
                reason=serializer.validated_data["reason"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        vo = get_vendor_sub_order(request.vendor, vo.public_id)
        return Response(VendorOrderDetailSerializer(vo).data, status=status.HTTP_200_OK)


class VendorReturnListView(generics.ListAPIView):
    """List ReturnRequests scoped strictly to the authorized vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.returns.manage"
    serializer_class = ReturnRequestSerializer

    def get_queryset(self):
        return list_vendor_returns(
            self.request.vendor,
            status_filter=self.request.query_params.get("status"),
        )


class VendorReturnDetailView(APIView):
    """Retrieve one ReturnRequest strictly scoped to the authorized vendor organization."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.returns.manage"

    def get(self, request, vendor_uuid, return_uuid):
        rr = get_vendor_return(request.vendor, return_uuid)
        if rr is None:
            return Response(
                {
                    "error": {
                        "code": "return_not_found",
                        "message": "Return request not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_200_OK)


class VendorReturnDecisionView(APIView):
    """Vendor decision (approve/reject) on a customer ReturnRequest."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.returns.manage"

    def post(self, request, vendor_uuid, return_uuid):
        serializer = ReturnDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rr = decide_return_request(
                actor=request.user,
                actor_role="vendor",
                vendor=request.vendor,
                return_uuid=return_uuid,
                request=request,
                **serializer.validated_data,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        rr = get_vendor_return(request.vendor, rr.public_id)
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_200_OK)


class VendorReturnReceiveView(APIView):
    """Mark an approved return received and restock inventory when enabled."""

    permission_classes = [IsAuthenticated, IsVendorMemberWithPermission]
    required_vendor_permission = "vendor.returns.manage"

    def post(self, request, vendor_uuid, return_uuid):
        serializer = ReturnReceiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rr = mark_return_received(
                actor=request.user,
                actor_role="vendor",
                vendor=request.vendor,
                return_uuid=return_uuid,
                request=request,
                **serializer.validated_data,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        rr = get_vendor_return(request.vendor, rr.public_id)
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Platform Administrator Order, Return & Simulated Refund Endpoints
# ---------------------------------------------------------------------------


class AdminOrderListView(generics.ListAPIView):
    """Monitor all parent & vendor sub-orders under platform RBAC (`platform.orders.view`)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.view"
    serializer_class = OrderListSerializer

    def get_queryset(self):
        params = self.request.query_params
        return list_admin_orders(
            status_filter=params.get("status"),
            payment_status=params.get("payment_status"),
            query=params.get("q"),
            created_after=params.get("created_after"),
            created_before=params.get("created_before"),
        )


class AdminOrderDetailView(APIView):
    """Retrieve full parent order & vendor sub-order details for platform admin."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.view"

    def get(self, request, order_uuid):
        order = get_admin_order(order_uuid)
        if order is None:
            return Response(
                {
                    "error": {
                        "code": "order_not_found",
                        "message": "Order not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminOrderDetailSerializer(order).data, status=status.HTTP_200_OK)


class AdminVendorOrderCancelView(APIView):
    """Platform-admin pre-dispatch sub-order cancellation override."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.manage"

    def post(self, request, vendor_order_uuid):
        serializer = CancelReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            vo = cancel_vendor_order(
                actor=request.user,
                actor_role="admin",
                vendor_order_uuid=vendor_order_uuid,
                reason=serializer.validated_data["reason"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        return Response(VendorOrderDetailSerializer(vo).data, status=status.HTTP_200_OK)


class AdminReturnListView(generics.ListAPIView):
    """Monitor all customer return requests across vendors."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.view"
    serializer_class = ReturnRequestSerializer

    def get_queryset(self):
        return list_admin_returns(status_filter=self.request.query_params.get("status"))


class AdminReturnDetailView(APIView):
    """Inspect a single ReturnRequest as platform admin."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.view"

    def get(self, request, return_uuid):
        rr = get_admin_return(return_uuid)
        if rr is None:
            return Response(
                {
                    "error": {
                        "code": "return_not_found",
                        "message": "Return request not found.",
                        "details": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_200_OK)


class AdminReturnDecisionView(APIView):
    """Platform-admin override return approval or rejection."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.manage"

    def post(self, request, return_uuid):
        serializer = ReturnDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rr = decide_return_request(
                actor=request.user,
                actor_role="admin",
                return_uuid=return_uuid,
                request=request,
                **serializer.validated_data,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)
        rr = get_admin_return(rr.public_id)
        return Response(ReturnRequestSerializer(rr).data, status=status.HTTP_200_OK)


class AdminRefundListView(generics.ListAPIView):
    """List simulated refund records (`platform.finance.view`)."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.finance.view"
    serializer_class = RefundRecordSerializer

    def get_queryset(self):
        return list_admin_refunds(status_filter=self.request.query_params.get("status"))


class AdminRefundCreateView(APIView):
    """Issue an idempotent simulated full or partial RefundRecord under platform RBAC."""

    permission_classes = [IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.orders.manage"

    def post(self, request, vendor_order_uuid):
        serializer = AdminRefundCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idem_key = _resolve_idempotency_key(request, serializer.validated_data)
        try:
            refund, created = create_simulated_refund(
                admin_user=request.user,
                vendor_order_uuid=vendor_order_uuid,
                idempotency_key=idem_key,
                amount=serializer.validated_data["amount"],
                return_uuid=serializer.validated_data["return_public_id"],
                reason=serializer.validated_data["reason"],
                simulate_outcome=serializer.validated_data["simulate_outcome"],
                request=request,
            )
        except OrderServiceError as exc:
            return _order_error_response(exc)

        data = RefundRecordSerializer(refund).data
        data["idempotent_replay"] = not created
        if refund.status == RefundStatus.FAILED:
            return Response(data, status=status.HTTP_402_PAYMENT_REQUIRED)
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
