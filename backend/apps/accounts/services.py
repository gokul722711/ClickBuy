"""Business services for customer registration, login, email verification, and password reset."""

from django.conf import settings
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from common.audit import record_audit_log
from common.permissions import clear_portal_session

from .models import Address, CustomerProfile, Permission, RBACScope, Role, UserPreference, UserRole
from .selectors import get_customer_auth_context, get_user_address, get_user_by_email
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


create_customer_records = _create_customer_records


def register_customer(*, email, password, full_name, phone_number="", request=None):
    """Register a customer account, assign role, merge any guest cart, and send email."""
    user = _create_customer_records(
        email=email,
        password=password,
        full_name=full_name,
        phone_number=phone_number,
    )
    if request is not None and hasattr(request, "session"):
        from apps.cart.services import merge_guest_cart_into_user_cart

        merge_guest_cart_into_user_cart(request=request, user=user)
    send_verification_email(user)
    return get_customer_auth_context(user)


def authenticate_customer_session(request, *, email, password):
    """Authenticate an email/password pair, start session, and merge any guest cart."""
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

    from apps.cart.selectors import GUEST_CART_SESSION_KEY
    from apps.cart.services import merge_guest_cart_into_user_cart

    pre_login_guest_token = (
        request.session.get(GUEST_CART_SESSION_KEY) if hasattr(request, "session") else None
    )
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    merge_guest_cart_into_user_cart(
        request=request,
        user=user,
        guest_token=pre_login_guest_token,
    )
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


def change_authenticated_password(*, request, user, current_password, new_password):
    """Verify current password, set new password, keep active session valid, and audit."""
    if not user.check_password(current_password):
        raise AccountServiceError(
            "Current password is incorrect.",
            code="invalid_current_password",
            status_code=400,
            field="current_password",
        )

    with transaction.atomic():
        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        record_audit_log(
            actor=user,
            action="auth.password_changed",
            target_type="user",
            target_id=user.public_id,
            request=request,
        )

    update_session_auth_hash(request, user)


def update_customer_profile(*, user, full_name=None, phone_number=None):
    """Update authenticated user's display name and CustomerProfile phone number."""
    with transaction.atomic():
        if full_name is not None:
            user.full_name = full_name.strip()
            user.save(update_fields=["full_name", "updated_at"])

        profile, _ = CustomerProfile.objects.get_or_create(user=user)
        if phone_number is not None:
            profile.phone_number = phone_number.strip()
            profile.save(update_fields=["phone_number", "updated_at"])

    return get_customer_auth_context(user)


def get_or_create_user_preference(user):
    """Return user's persisted regional/language preference record."""
    preference, _ = UserPreference.objects.get_or_create(user=user)
    return preference


def update_user_preference(*, user, **data):
    """Update independent regional/language preferences for the authenticated user."""
    allowed = {"language", "currency", "country", "time_zone", "tax_jurisdiction"}
    with transaction.atomic():
        preference, _ = UserPreference.objects.select_for_update().get_or_create(user=user)
        updated = []
        for field in allowed:
            if field in data:
                setattr(preference, field, data[field])
                updated.append(field)
        if updated:
            preference.save(update_fields=[*updated, "updated_at"])
    return preference


def create_user_address(*, user, **data):
    """Create a delivery/billing address and enforce per-user single default constraints."""
    with transaction.atomic():
        if data.get("is_default_shipping"):
            Address.objects.filter(user=user, is_default_shipping=True).update(
                is_default_shipping=False
            )
        if data.get("is_default_billing"):
            Address.objects.filter(user=user, is_default_billing=True).update(
                is_default_billing=False
            )
        return Address.objects.create(user=user, **data)


def update_user_address(*, user, address_uuid, **data):
    """Update a user-owned address safely preserving default address uniqueness."""
    with transaction.atomic():
        address = Address.objects.select_for_update().filter(
            user=user, public_id=address_uuid
        ).first()
        if address is None:
            raise AccountServiceError(
                "Address not found.",
                code="address_not_found",
                status_code=404,
            )

        if data.get("is_default_shipping"):
            Address.objects.filter(user=user, is_default_shipping=True).exclude(
                pk=address.pk
            ).update(is_default_shipping=False)
        if data.get("is_default_billing"):
            Address.objects.filter(user=user, is_default_billing=True).exclude(
                pk=address.pk
            ).update(is_default_billing=False)

        updated = []
        for field, value in data.items():
            setattr(address, field, value)
            updated.append(field)
        if updated:
            address.save(update_fields=[*updated, "updated_at"])
        return address


def delete_user_address(*, user, address_uuid):
    """Delete an address strictly owned by the given user."""
    address = get_user_address(user, address_uuid)
    if address is None:
        raise AccountServiceError(
            "Address not found.",
            code="address_not_found",
            status_code=404,
        )
    address.delete()


def _resolve_scoped_permissions(scope, permission_codes):
    """Verify all requested permission codes exist and match the target role scope."""
    if not permission_codes:
        return []
    perms = list(Permission.objects.filter(code__in=permission_codes))
    found_codes = {p.code for p in perms}
    missing = sorted(set(permission_codes) - found_codes)
    if missing:
        raise AccountServiceError(
            f"Unknown permission codes: {', '.join(missing)}.",
            code="invalid_permissions",
            status_code=400,
            field="permission_codes",
        )
    wrong_scope = [p.code for p in perms if p.scope != scope]
    if wrong_scope:
        raise AccountServiceError(
            f"Permissions do not belong to '{scope}' scope: {', '.join(wrong_scope)}.",
            code="invalid_permission_scope",
            status_code=400,
            field="permission_codes",
        )
    return perms


def create_rbac_role(
    *, actor, code, scope, name, description="", permission_codes=None, request=None
):
    """Create a configurable RBAC role with scope-validated permissions."""
    if Role.objects.filter(code=code).exists():
        raise AccountServiceError(
            f"Role '{code}' already exists.",
            code="role_exists",
            status_code=400,
            field="code",
        )
    perms = _resolve_scoped_permissions(scope, permission_codes or [])
    with transaction.atomic():
        role = Role.objects.create(
            code=code,
            scope=scope,
            name=name if isinstance(name, dict) else {"en": str(name)},
            description=description,
            is_system=False,
            is_active=True,
        )
        if perms:
            role.permissions.set(perms)
        record_audit_log(
            actor=actor,
            action="rbac.role_created",
            target_type="role",
            target_id=role.public_id,
            changes={
                "code": role.code,
                "scope": role.scope,
                "permissions": [p.code for p in perms],
            },
            request=request,
        )
    return Role.objects.prefetch_related("permissions").get(pk=role.pk)


def update_rbac_role(*, actor, role_uuid, data, request=None):
    """Update an existing RBAC role (preserving system role codes/scopes)."""
    role = Role.objects.prefetch_related("permissions").filter(public_id=role_uuid).first()
    if role is None:
        raise AccountServiceError("Role not found.", code="role_not_found", status_code=404)

    if role.is_system and ("code" in data or "scope" in data):
        raise AccountServiceError(
            "System role code and scope cannot be modified.",
            code="system_role_immutable",
            status_code=400,
        )

    target_scope = data.get("scope", role.scope)
    perms = None
    if "permission_codes" in data:
        perms = _resolve_scoped_permissions(target_scope, data["permission_codes"])

    with transaction.atomic():
        updated = []
        for field in ("name", "description", "is_active", "code", "scope"):
            if field in data:
                setattr(role, field, data[field])
                updated.append(field)
        if updated:
            role.save(update_fields=[*updated, "updated_at"])
        if perms is not None:
            role.permissions.set(perms)
        record_audit_log(
            actor=actor,
            action="rbac.role_updated",
            target_type="role",
            target_id=role.public_id,
            changes={"updated": updated, "permission_codes": data.get("permission_codes")},
            request=request,
        )
    return Role.objects.prefetch_related("permissions").get(pk=role.pk)


def suspend_customer_account(*, admin_user, user_uuid, reason, request=None):
    """Suspend a customer account while protecting self-suspension and super administrators."""
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise AccountServiceError(
            "A suspension reason is required.",
            code="reason_required",
            status_code=400,
            field="reason",
        )
    with transaction.atomic():
        user = User.objects.select_for_update().filter(
            public_id=user_uuid, customer_profile__isnull=False
        ).first()
        if user is None:
            raise AccountServiceError(
                "Customer account not found.", code="customer_not_found", status_code=404
            )
        if user.pk == admin_user.pk:
            raise AccountServiceError(
                "Administrators cannot suspend their own account.",
                code="self_suspension_forbidden",
                status_code=400,
            )
        if UserRole.objects.filter(
            user=user,
            is_active=True,
            role__code="super_administrator",
            role__scope=RBACScope.PLATFORM,
        ).exists():
            raise AccountServiceError(
                "Cannot suspend an active Super Administrator via customer management.",
                code="super_admin_protected",
                status_code=403,
            )
        if not user.is_active:
            raise AccountServiceError(
                "Customer account is already inactive.",
                code="already_inactive",
                status_code=409,
            )
        user.is_active = False
        user.save(update_fields=["is_active", "updated_at"])
        record_audit_log(
            actor=admin_user,
            action="customer.suspended",
            target_type="user",
            target_id=user.public_id,
            changes={"email": user.email, "reason": cleaned_reason},
            request=request,
        )
    return user


def reactivate_customer_account(*, admin_user, user_uuid, note="", request=None):
    """Reactivate a suspended customer account."""
    with transaction.atomic():
        user = User.objects.select_for_update().filter(
            public_id=user_uuid, customer_profile__isnull=False
        ).first()
        if user is None:
            raise AccountServiceError(
                "Customer account not found.", code="customer_not_found", status_code=404
            )
        if user.is_active:
            raise AccountServiceError(
                "Customer account is already active.",
                code="already_active",
                status_code=409,
            )
        user.is_active = True
        user.save(update_fields=["is_active", "updated_at"])
        record_audit_log(
            actor=admin_user,
            action="customer.reactivated",
            target_type="user",
            target_id=user.public_id,
            changes={"email": user.email, "note": (note or "").strip()},
            request=request,
        )
    return user


def assign_user_role(*, actor, user_uuid, role_code, request=None):
    """Assign a platform or customer RBAC role to a user (platform.rbac.manage)."""
    with transaction.atomic():
        target_user = User.objects.select_for_update().filter(public_id=user_uuid).first()
        if target_user is None:
            raise AccountServiceError("User not found.", code="user_not_found", status_code=404)
        role = Role.objects.filter(
            code=role_code,
            scope__in=[RBACScope.PLATFORM, RBACScope.CUSTOMER],
            is_active=True,
        ).first()
        if role is None:
            raise AccountServiceError(
                f"Invalid platform/customer role '{role_code}'.",
                code="invalid_role_code",
                status_code=400,
                field="role_code",
            )
        user_role, created = UserRole.objects.get_or_create(
            user=target_user,
            role=role,
            defaults={"assigned_by": actor, "is_active": True},
        )
        if not created and not user_role.is_active:
            user_role.is_active = True
            user_role.assigned_by = actor
            user_role.save(update_fields=["is_active", "assigned_by", "updated_at"])
        record_audit_log(
            actor=actor,
            action="rbac.user_role_assigned",
            target_type="user",
            target_id=target_user.public_id,
            changes={"email": target_user.email, "role_code": role.code, "scope": role.scope},
            request=request,
        )
    return user_role


def revoke_user_role(*, actor, user_uuid, role_uuid, request=None):
    """Revoke an assigned platform or customer RBAC role while protecting last super admin."""
    with transaction.atomic():
        target_user = User.objects.select_for_update().filter(public_id=user_uuid).first()
        if target_user is None:
            raise AccountServiceError("User not found.", code="user_not_found", status_code=404)
        assignment = (
            UserRole.objects.select_for_update(of=("self",))
            .select_related("role")
            .filter(user=target_user, role__public_id=role_uuid, is_active=True)
            .first()
        )
        if assignment is None:
            raise AccountServiceError(
                "Active role assignment not found for user.",
                code="user_role_not_found",
                status_code=404,
            )
        if assignment.role.code == "super_administrator":
            if target_user.pk == actor.pk:
                raise AccountServiceError(
                    "Administrators cannot revoke their own super_administrator role.",
                    code="self_demotion_forbidden",
                    status_code=400,
                )
            other_admins = (
                UserRole.objects.filter(
                    role__code="super_administrator",
                    role__scope=RBACScope.PLATFORM,
                    is_active=True,
                    user__is_active=True,
                )
                .exclude(user=target_user)
                .exists()
            )
            if not other_admins:
                raise AccountServiceError(
                    "Platform must retain at least one active super_administrator.",
                    code="last_super_admin_protected",
                    status_code=400,
                )
        assignment.is_active = False
        assignment.save(update_fields=["is_active", "updated_at"])
        record_audit_log(
            actor=actor,
            action="rbac.user_role_revoked",
            target_type="user",
            target_id=target_user.public_id,
            changes={"email": target_user.email, "role_code": assignment.role.code},
            request=request,
        )
