from django.urls import path
from reviews.views import (
    AdminReviewFilterListAPIView,
    AdminReviewModerateAPIView,
    AdminSendNotificationAPIView,
    CustomerProductReviewCreateAPIView,
    CustomerProductReviewFilterListAPIView,
    SellerProductReviewListAPIView,
    SuperAdminDeleteReviewAPIView,
    UserDeviceTokenRegisterAPIView,
    UserNotificationListAPIView,
    UserNotificationMarkReadAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/<int:review_id>/", SuperAdminDeleteReviewAPIView.as_view(), name="sa-delete-review"),

    # ==================== #A ADMIN APIs ====================
    path("admin/list/", AdminReviewFilterListAPIView.as_view(), name="admin-reviews-list"),
    path("admin/<int:review_id>/moderate/", AdminReviewModerateAPIView.as_view(), name="admin-review-moderate"),
    path("admin/notifications/send/", AdminSendNotificationAPIView.as_view(), name="admin-send-notification"),

    # ==================== #S SELLER APIs ====================
    path("seller/list/", SellerProductReviewListAPIView.as_view(), name="seller-reviews-list"),

    # ==================== #C CUSTOMER & SHARED NOTIFICATIONS APIs ====================
    path("customer/", CustomerProductReviewCreateAPIView.as_view(), name="customer-review-create"),
    path("customer/list/", CustomerProductReviewFilterListAPIView.as_view(), name="customer-reviews-list"),
    path("notifications/", UserNotificationListAPIView.as_view(), name="user-notifications"),
    path("notifications/<int:notification_id>/read/", UserNotificationMarkReadAPIView.as_view(), name="user-notification-read"),
    path("notifications/device-token/", UserDeviceTokenRegisterAPIView.as_view(), name="user-device-token"),
]
