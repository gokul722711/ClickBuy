"""Common API routes."""

from django.urls import path

from .audit_views import AdminAuditLogListView, I18nConfigView
from .superadmin_views import AdminDashboardView, AdminPlatformSettingsView
from .views import HealthCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="api-health"),
    path("i18n/config/", I18nConfigView.as_view(), name="api-i18n-config"),
    path("admin/dashboard/", AdminDashboardView.as_view(), name="admin-dashboard"),
    path("admin/settings/", AdminPlatformSettingsView.as_view(), name="admin-platform-settings"),
    path("admin/audit-logs/", AdminAuditLogListView.as_view(), name="admin-audit-log-list"),
]
