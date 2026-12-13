from django.urls import path
from promotions.views import (
    AdminCouponCreateAPIView,
    AdminCouponFilterListAPIView,
    AdminFlashDealListCreateAPIView,
    CustomerCouponValidateAPIView,
    CustomerFlashDealListAPIView,
    SellerCouponCreateAPIView,
    SellerCouponFilterListAPIView,
    SuperAdminDisableAllExpiredCouponsAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/coupons/purge-expired/", SuperAdminDisableAllExpiredCouponsAPIView.as_view(), name="sa-purge-coupons"),

    # ==================== #A ADMIN APIs ====================
    path("admin/coupons/", AdminCouponCreateAPIView.as_view(), name="admin-coupon-create"),
    path("admin/coupons/list/", AdminCouponFilterListAPIView.as_view(), name="admin-coupons-list"),
    path("admin/flash-deals/", AdminFlashDealListCreateAPIView.as_view(), name="admin-flash-deals"),

    # ==================== #S SELLER APIs ====================
    path("seller/coupons/", SellerCouponCreateAPIView.as_view(), name="seller-coupon-create"),
    path("seller/coupons/list/", SellerCouponFilterListAPIView.as_view(), name="seller-coupons-list"),

    # ==================== #C CUSTOMER APIs ====================
    path("customer/flash-deals/", CustomerFlashDealListAPIView.as_view(), name="customer-flash-deals"),
    path("customer/coupons/validate/", CustomerCouponValidateAPIView.as_view(), name="customer-coupon-validate"),
]
