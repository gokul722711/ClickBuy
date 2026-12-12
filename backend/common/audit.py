"""Shared audit logging service and client IP extraction helpers."""

from .models import AuditLog


def get_client_ip(request):
    """Extract client IP address safely if request is provided."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def record_audit_log(*, actor=None, action, target_type, target_id, changes=None, request=None):
    """Persist an immutable AuditLog entry for security, RBAC, vendor, or catalog actions."""
    is_auth = actor is not None and getattr(actor, "is_authenticated", False)
    resolved_actor = actor if is_auth else None
    return AuditLog.objects.create(
        actor=resolved_actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        changes=changes or {},
        ip_address=get_client_ip(request),
    )
