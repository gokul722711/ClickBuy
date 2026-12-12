"""Platform RBAC administration routes under /api/v1/admin/."""

from django.urls import path

from .me_views import AdminPermissionListView, AdminRoleDetailView, AdminRoleListCreateView

urlpatterns = [
    path("permissions/", AdminPermissionListView.as_view(), name="admin-permission-list"),
    path("roles/", AdminRoleListCreateView.as_view(), name="admin-role-list-create"),
    path("roles/<uuid:role_uuid>/", AdminRoleDetailView.as_view(), name="admin-role-detail"),
]
