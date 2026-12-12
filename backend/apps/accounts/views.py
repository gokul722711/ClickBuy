"""Thin DRF views for ClickBuy customer authentication."""

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.throttles import (
    AuthEmailVerifyThrottle,
    AuthLoginThrottle,
    AuthPasswordResetThrottle,
    AuthRegisterThrottle,
)

from .selectors import get_customer_auth_context
from .serializers import (
    AuthUserSerializer,
    CustomerLoginSerializer,
    CustomerRegisterSerializer,
    EmailVerificationConfirmSerializer,
    EmailVerificationSendSerializer,
    ForgotPasswordSerializer,
    PasswordChangeSerializer,
    ResetPasswordSerializer,
)
from .services import (
    AccountServiceError,
    authenticate_customer_session,
    change_authenticated_password,
    confirm_email_verification,
    logout_session,
    register_customer,
    request_email_verification,
    reset_password_with_token,
    send_password_reset_email,
)


def _service_error_response(exc):
    """Format AccountServiceError using the standard API error envelope."""
    details = {exc.field: [exc.message]} if exc.field else {}
    return Response(
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": details,
            }
        },
        status=exc.status_code,
    )


class CsrfCookieView(APIView):
    """Issue CSRF cookie for SPA clients using Django Session Authentication."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"detail": "CSRF cookie set."}, status=status.HTTP_200_OK)


class CustomerRegisterView(APIView):
    """Register a new customer account."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthRegisterThrottle]

    def post(self, request):
        serializer = CustomerRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = register_customer(request=request, **serializer.validated_data)
        except AccountServiceError as exc:
            return _service_error_response(exc)

        output = AuthUserSerializer(user, context={"language": request.LANGUAGE_CODE})
        return Response(output.data, status=status.HTTP_201_CREATED)


class CustomerLoginView(APIView):
    """Authenticate with email + password and establish a Django session."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthLoginThrottle]

    def post(self, request):
        serializer = CustomerLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = authenticate_customer_session(request, **serializer.validated_data)
        except AccountServiceError as exc:
            return _service_error_response(exc)

        output = AuthUserSerializer(user, context={"language": request.LANGUAGE_CODE})
        return Response(output.data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """End the current authenticated session (CSRF-protected via SessionAuthentication)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout_session(request)
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class CurrentCustomerView(APIView):
    """Return safe profile and role summary for the authenticated user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = get_customer_auth_context(request.user)
        output = AuthUserSerializer(user, context={"language": request.LANGUAGE_CODE})
        return Response(output.data, status=status.HTTP_200_OK)


class EmailVerificationSendView(APIView):
    """Send or resend an email verification token."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthEmailVerifyThrottle]

    def post(self, request):
        serializer = EmailVerificationSendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not request.user.is_authenticated and not serializer.validated_data["email"]:
            return Response(
                {
                    "error": {
                        "code": "email_required",
                        "message": "An email address is required when unauthenticated.",
                        "details": {"email": ["This field is required."]},
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            request_email_verification(
                acting_user=request.user,
                email=serializer.validated_data["email"],
            )
        except AccountServiceError as exc:
            return _service_error_response(exc)

        return Response(
            {
                "detail": (
                    "If an unverified account matches that email, "
                    "a verification email has been sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class EmailVerificationConfirmView(APIView):
    """Confirm a user's email address using uid + single-use verification token."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthEmailVerifyThrottle]

    def post(self, request):
        serializer = EmailVerificationConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = confirm_email_verification(**serializer.validated_data)
        except AccountServiceError as exc:
            return _service_error_response(exc)

        return Response(
            {
                "detail": "Email verified successfully.",
                "is_email_verified": user.is_email_verified,
                "email_verified_at": user.email_verified_at,
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordView(APIView):
    """Initiate password recovery without disclosing account existence."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthPasswordResetThrottle]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        send_password_reset_email(email=serializer.validated_data["email"])
        return Response(
            {
                "detail": (
                    "If an account exists for that email address, "
                    "password reset instructions have been sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class ResetPasswordView(APIView):
    """Complete password reset using uid, token, and validated new password."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthPasswordResetThrottle]

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reset_password_with_token(**serializer.validated_data)
        except AccountServiceError as exc:
            return _service_error_response(exc)

        return Response(
            {"detail": "Password has been reset successfully."},
            status=status.HTTP_200_OK,
        )


class PasswordChangeView(APIView):
    """Change password for the authenticated user while keeping the active session valid."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        try:
            change_authenticated_password(
                request=request,
                user=request.user,
                **serializer.validated_data,
            )
        except AccountServiceError as exc:
            return _service_error_response(exc)

        return Response(
            {"detail": "Password changed successfully."},
            status=status.HTTP_200_OK,
        )
