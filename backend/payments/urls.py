from django.urls import path
from payments.views import (
    AdminRefundCreateAPIView,
    AdminRefundFilterListAPIView,
    AdminTransactionFilterListAPIView,
    CustomerOrderInvoiceAPIView,
    CustomerRazorpayOrderCreateAPIView,
    CustomerRazorpayVerifyAPIView,
    RazorpayWebhookAPIView,
    SellerSubscriptionCurrentAPIView,
    SellerSubscriptionPlanListAPIView,
    SuperAdminSubscriptionPlanListCreateAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/plans/", SuperAdminSubscriptionPlanListCreateAPIView.as_view(), name="sa-subscription-plans"),

    # ==================== #A ADMIN APIs ====================
    path("admin/transactions/list/", AdminTransactionFilterListAPIView.as_view(), name="admin-transactions-list"),
    path("admin/refunds/", AdminRefundCreateAPIView.as_view(), name="admin-refund-create"),
    path("admin/refunds/list/", AdminRefundFilterListAPIView.as_view(), name="admin-refunds-list"),

    # ==================== #S SELLER APIs ====================
    path("seller/plans/", SellerSubscriptionPlanListAPIView.as_view(), name="seller-subscription-plans"),
    path("seller/subscription/", SellerSubscriptionCurrentAPIView.as_view(), name="seller-subscription-current"),

    # ==================== #C CUSTOMER & WEBHOOK APIs ====================
    path("customer/razorpay/create-order/", CustomerRazorpayOrderCreateAPIView.as_view(), name="customer-rzp-create"),
    path("customer/razorpay/verify/", CustomerRazorpayVerifyAPIView.as_view(), name="customer-rzp-verify"),
    path("customer/orders/<int:order_id>/invoice/", CustomerOrderInvoiceAPIView.as_view(), name="customer-order-invoice"),
    path("webhooks/razorpay/", RazorpayWebhookAPIView.as_view(), name="razorpay-webhook"),
]
