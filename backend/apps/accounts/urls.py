"""Authentication URL routes under /api/v1/auth/."""

from django.urls import path

from .views import (
    CsrfCookieView,
    CurrentCustomerView,
    CustomerLoginView,
    CustomerRegisterView,
    EmailVerificationConfirmView,
    EmailVerificationSendView,
    ForgotPasswordView,
    LogoutView,
    PasswordChangeView,
    ResetPasswordView,
)

urlpatterns = [
    path("csrf/", CsrfCookieView.as_view(), name="auth-csrf"),
    path("register/", CustomerRegisterView.as_view(), name="auth-register"),
    path("login/", CustomerLoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", CurrentCustomerView.as_view(), name="auth-me"),
    path(
        "email/verification/send/",
        EmailVerificationSendView.as_view(),
        name="auth-email-verification-send",
    ),
    path(
        "email/verification/confirm/",
        EmailVerificationConfirmView.as_view(),
        name="auth-email-verification-confirm",
    ),
    path("password/forgot/", ForgotPasswordView.as_view(), name="auth-password-forgot"),
    path("password/reset/", ResetPasswordView.as_view(), name="auth-password-reset"),
    path("password/change/", PasswordChangeView.as_view(), name="auth-password-change"),
]
