from django.urls import path
from accounts.views import (
    AdminUserDetailAPIView,
    AvatarUploadAPIView,
    ChangePasswordAPIView,
    CustomerAddressDetailAPIView,
    CustomerAddressListCreateAPIView,
    CustomerProfileAPIView,
    LoginAPIView,
    LogoutAPIView,
    MeAPIView,
    PasswordResetConfirmAPIView,
    PasswordResetRequestAPIView,
    RefreshTokenAPIView,
    RegisterAPIView,
    SellerDocumentDeleteAPIView,
    SellerDocumentListCreateAPIView,
    SellerProfileAPIView,
    SendOTPAPIView,
    SuperAdminUserRoleStatusAPIView,
    VerifyOTPAPIView,
)

urlpatterns = [
    # ==================== SHARED AUTH (#SA #A #S #C) ====================
    path("auth/register/", RegisterAPIView.as_view(), name="accounts-register"),
    path("auth/otp/send/", SendOTPAPIView.as_view(), name="accounts-otp-send"),
    path("auth/otp/verify/", VerifyOTPAPIView.as_view(), name="accounts-otp-verify"),
    path("auth/login/", LoginAPIView.as_view(), name="accounts-login"),
    path("auth/token/refresh/", RefreshTokenAPIView.as_view(), name="accounts-token-refresh"),
    path("auth/logout/", LogoutAPIView.as_view(), name="accounts-logout"),
    path("auth/password/reset/request/", PasswordResetRequestAPIView.as_view(), name="accounts-pwd-reset-req"),
    path("auth/password/reset/confirm/", PasswordResetConfirmAPIView.as_view(), name="accounts-pwd-reset-confirm"),
    path("auth/password/change/", ChangePasswordAPIView.as_view(), name="accounts-pwd-change"),
    path("auth/me/", MeAPIView.as_view(), name="accounts-me"),
    path("auth/avatar/", AvatarUploadAPIView.as_view(), name="accounts-avatar"),

    # ==================== #C CUSTOMER APIs ====================
    path("customer/profile/", CustomerProfileAPIView.as_view(), name="customer-profile"),
    path("customer/addresses/", CustomerAddressListCreateAPIView.as_view(), name="customer-address-list-create"),
    path("customer/addresses/<int:address_id>/", CustomerAddressDetailAPIView.as_view(), name="customer-address-detail"),

    # ==================== #S SELLER APIs ====================
    path("seller/profile/", SellerProfileAPIView.as_view(), name="seller-profile"),
    path("seller/documents/", SellerDocumentListCreateAPIView.as_view(), name="seller-doc-list-create"),
    path("seller/documents/<int:doc_id>/", SellerDocumentDeleteAPIView.as_view(), name="seller-doc-delete"),

    # ==================== #A ADMIN APIs ====================
    path("admin/users/<int:user_id>/", AdminUserDetailAPIView.as_view(), name="admin-user-detail"),

    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/users/<int:user_id>/role/", SuperAdminUserRoleStatusAPIView.as_view(), name="superadmin-user-role"),
]
