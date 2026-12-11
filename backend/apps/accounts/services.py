"""Business services for customer registration, login, email verification, and password reset."""

from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from common.permissions import clear_portal_session

from .models import CustomerProfile, RBACScope, Role, UserRole
from .selectors import get_customer_auth_context, get_user_by_email
from .tokens import (
    decode_user_from_uid,
    email_verification_token_generator,
    encode_user_uid,
)

User = get_user_model()


class AccountServiceError(Exception):
    """Domain error raised by accounts services with machine-readable code and HTTP status."""

    def __init__(self, message, code="account_error", status_code=400, field=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.field = field


def _create_customer_records(email, password, full_name, phone_number):
    """Create User, CustomerProfile, and registered_customer UserRole atomically."""
    normalized_email = User.objects.normalize_email(email)
    if User.objects.filter(email=normalized_email).exists():
        raise AccountServiceError(
            "An account with this email address already exists.",
            code="email_already_exists",
            status_code=400,
            field="email",
        )

    customer_role = Role.objects.filter(
        code="registered_customer",
        scope=RBACScope.CUSTOMER,
        is_active=True,
    ).first()
    if customer_role is None:
        raise AccountServiceError(
            "System customer role is not configured.",
            code="rbac_not_configured",
            status_code=500,
        )

    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=normalized_email,
                password=password,
                full_name=full_name.strip(),
            )
            CustomerProfile.objects.create(
                user=user,
                phone_number=phone_number.strip(),
            )
            UserRole.objects.create(user=user, role=customer_role)
    except IntegrityError as exc:
        raise AccountServiceError(
            "An account with this email address already exists.",
            code="email_already_exists",
            status_code=400,
            field="email",
        ) from exc

    return user


def register_customer(*, email, password, full_name, phone_number=""):
    """Register a customer account, assign registered_customer role, and send verification email."""
    user = _create_customer_records(
        email=email,
        password=password,
        full_name=full_name,
        phone_number=phone_number,
    )
    send_verification_email(user)
    return get_customer_auth_context(user)


def authenticate_customer_session(request, *, email, password):
    """Authenticate an email/password pair and start a Django session."""
    user = get_user_by_email(email)
    if user is None:
        # Constant-time mitigation when email is unknown
        User().set_password(password)
        raise AccountServiceError(
            "Invalid email address or password.",
            code="invalid_credentials",
            status_code=401,
        )

    if not user.check_password(password):
        raise AccountServiceError(
            "Invalid email address or password.",
            code="invalid_credentials",
            status_code=401,
        )

    if not user.is_active:
        raise AccountServiceError(
            "This account is inactive.",
            code="account_inactive",
            status_code=403,
        )

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return get_customer_auth_context(user)


def logout_session(request):
    """Clear portal context and end the current authenticated Django session."""
    clear_portal_session(request)
    logout(request)


def send_verification_email(user):
    """Generate an email verification token and send verification email via Django EMAIL_BACKEND."""
    if not user or not user.is_active or user.is_email_verified:
        return False

    uid = encode_user_uid(user)
    token = email_verification_token_generator.make_token(user)
    verify_url = (
        f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email"
        f"?uid={uid}&token={token}"
    )
    send_mail(
        subject="Verify your ClickBuy email address",
        message=(
            f"Hello {user.get_full_name()},\n\n"
            "Verify your ClickBuy email address using the link or verification details below:\n"
            f"Link: {verify_url}\n"
            f"UID: {uid}\n"
            f"Token: {token}\n"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    return True


def request_email_verification(*, acting_user=None, email=""):
    """Dispatch verification email for an authenticated user or unenumerated email address."""
    if acting_user is not None and acting_user.is_authenticated:
        if acting_user.is_email_verified:
            raise AccountServiceError(
                "Email address is already verified.",
                code="already_verified",
                status_code=400,
            )
        send_verification_email(acting_user)
        return

    if email:
        user = get_user_by_email(email)
        if user is not None and user.is_active and not user.is_email_verified:
            send_verification_email(user)


def confirm_email_verification(*, uid, token):
    """Verify a user's email address from uid + single-use verification token."""
    user = decode_user_from_uid(uid)
    if user is None or not email_verification_token_generator.check_token(user, token):
        raise AccountServiceError(
            "The verification token is invalid or has expired.",
            code="invalid_verification_token",
            status_code=400,
        )

    with transaction.atomic():
        user.is_email_verified = True
        user.email_verified_at = timezone.now()
        user.save(update_fields=["is_email_verified", "email_verified_at", "updated_at"])

    return get_customer_auth_context(user)


def send_password_reset_email(*, email):
    """Send password reset instructions without disclosing whether the email is registered."""
    user = get_user_by_email(email)
    if user is None or not user.is_active or not user.has_usable_password():
        return

    uid = encode_user_uid(user)
    token = default_token_generator.make_token(user)
    reset_url = (
        f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password"
        f"?uid={uid}&token={token}"
    )
    send_mail(
        subject="Reset your ClickBuy password",
        message=(
            f"Hello {user.get_full_name()},\n\n"
            "Reset your ClickBuy password using the link or reset details below:\n"
            f"Link: {reset_url}\n"
            f"UID: {uid}\n"
            f"Token: {token}\n"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def reset_password_with_token(*, uid, token, new_password):
    """Validate password reset token and update password, invalidating the token."""
    user = decode_user_from_uid(uid)
    if user is None or not default_token_generator.check_token(user, token):
        raise AccountServiceError(
            "The password reset token is invalid or has expired.",
            code="invalid_reset_token",
            status_code=400,
        )

    with transaction.atomic():
        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
