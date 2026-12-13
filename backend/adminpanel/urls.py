from django.urls import path
from adminpanel.views import (
    AdminBannerDetailAPIView,
    AdminBannerListCreateAPIView,
    AdminDashboardAPIView,
    AdminSellerDetailAPIView,
    AdminSellerFilterListAPIView,
    AdminSellerVerifyAPIView,
    AdminUserFilterListAPIView,
    AdminUserStatusAPIView,
    CustomerActiveBannerListAPIView,
    SuperAdminAdminListAPIView,
    SuperAdminAuditLogListAPIView,
    SuperAdminCommissionListCreateAPIView,
    SuperAdminCreateAdminAPIView,
    SuperAdminPlatformSettingsAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/admins/", SuperAdminCreateAdminAPIView.as_view(), name="superadmin-create-admin"),
    path("superadmin/admins/list/", SuperAdminAdminListAPIView.as_view(), name="superadmin-list-admins"),
    path("superadmin/commissions/", SuperAdminCommissionListCreateAPIView.as_view(), name="superadmin-commissions"),
    path("superadmin/settings/", SuperAdminPlatformSettingsAPIView.as_view(), name="superadmin-settings"),
    path("superadmin/audit-logs/list/", SuperAdminAuditLogListAPIView.as_view(), name="superadmin-audit-logs"),

    # ==================== #A ADMIN APIs ====================
    path("admin/dashboard/", AdminDashboardAPIView.as_view(), name="admin-dashboard"),
    path("admin/users/list/", AdminUserFilterListAPIView.as_view(), name="admin-users-list"),
    path("admin/users/<int:user_id>/status/", AdminUserStatusAPIView.as_view(), name="admin-user-status"),
    path("admin/sellers/list/", AdminSellerFilterListAPIView.as_view(), name="admin-sellers-list"),
    path("admin/sellers/<int:seller_id>/", AdminSellerDetailAPIView.as_view(), name="admin-seller-detail"),
    path("admin/sellers/<int:seller_id>/verify/", AdminSellerVerifyAPIView.as_view(), name="admin-seller-verify"),
    path("admin/banners/", AdminBannerListCreateAPIView.as_view(), name="admin-banners-list-create"),
    path("admin/banners/<int:banner_id>/", AdminBannerDetailAPIView.as_view(), name="admin-banner-detail"),

    # ==================== #C CUSTOMER APIs ====================
    path("customer/banners/", CustomerActiveBannerListAPIView.as_view(), name="customer-active-banners"),
]
