"""Platform RBAC and customer administration routes under /api/v1/admin/."""

from django.urls import path

from .admin_views import (
    AdminCustomerDetailView,
    AdminCustomerListView,
    AdminCustomerReactivateView,
    AdminCustomerSuspendView,
    AdminUserRoleListAssignView,
    AdminUserRoleRevokeView,
)
from .me_views import AdminPermissionListView, AdminRoleDetailView, AdminRoleListCreateView

urlpatterns = [
    path("permissions/", AdminPermissionListView.as_view(), name="admin-permission-list"),
    path("roles/", AdminRoleListCreateView.as_view(), name="admin-role-list-create"),
    path("roles/<uuid:role_uuid>/", AdminRoleDetailView.as_view(), name="admin-role-detail"),
    path(
        "users/<uuid:user_uuid>/roles/",
        AdminUserRoleListAssignView.as_view(),
        name="admin-user-role-assign",
    ),
    path(
        "users/<uuid:user_uuid>/roles/<uuid:role_uuid>/",
        AdminUserRoleRevokeView.as_view(),
        name="admin-user-role-revoke",
    ),
    path("customers/", AdminCustomerListView.as_view(), name="admin-customer-list"),
    path(
        "customers/<uuid:user_uuid>/",
        AdminCustomerDetailView.as_view(),
        name="admin-customer-detail",
    ),
    path(
        "customers/<uuid:user_uuid>/suspend/",
        AdminCustomerSuspendView.as_view(),
        name="admin-customer-suspend",
    ),
    path(
        "customers/<uuid:user_uuid>/reactivate/",
        AdminCustomerReactivateView.as_view(),
        name="admin-customer-reactivate",
    ),
]
