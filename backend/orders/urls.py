from django.urls import path
from orders.views import (
    AdminOrderDetailAPIView,
    AdminOrderFilterListAPIView,
    AdminReturnFilterListAPIView,
    AdminReturnResolveAPIView,
    AdminShippingMethodDetailAPIView,
    AdminShippingMethodListCreateAPIView,
    CustomerCheckoutAPIView,
    CustomerOrderCancelAPIView,
    CustomerOrderDetailAPIView,
    CustomerOrderFilterListAPIView,
    CustomerReturnCreateAPIView,
    CustomerShippingMethodListAPIView,
    SellerOrderDetailAPIView,
    SellerOrderFilterListAPIView,
    SellerOrderItemStatusAPIView,
    SellerReturnFilterListAPIView,
    SellerShipmentCreateAPIView,
    SellerShipmentTrackingAddAPIView,
    SuperAdminForceOrderStatusAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/<int:order_id>/force-status/", SuperAdminForceOrderStatusAPIView.as_view(), name="sa-order-force-status"),

    # ==================== #A ADMIN APIs ====================
    path("admin/shipping-methods/", AdminShippingMethodListCreateAPIView.as_view(), name="admin-shipping-methods"),
    path("admin/shipping-methods/<int:method_id>/", AdminShippingMethodDetailAPIView.as_view(), name="admin-shipping-method-detail"),
    path("admin/list/", AdminOrderFilterListAPIView.as_view(), name="admin-orders-list"),
    path("admin/<int:order_id>/", AdminOrderDetailAPIView.as_view(), name="admin-order-detail"),
    path("admin/returns/list/", AdminReturnFilterListAPIView.as_view(), name="admin-returns-list"),
    path("admin/returns/<int:return_id>/resolve/", AdminReturnResolveAPIView.as_view(), name="admin-return-resolve"),

    # ==================== #S SELLER APIs ====================
    path("seller/list/", SellerOrderFilterListAPIView.as_view(), name="seller-orders-list"),
    path("seller/<int:order_id>/", SellerOrderDetailAPIView.as_view(), name="seller-order-detail"),
    path("seller/<int:order_id>/items/status/", SellerOrderItemStatusAPIView.as_view(), name="seller-order-item-status"),
    path("seller/<int:order_id>/shipments/", SellerShipmentCreateAPIView.as_view(), name="seller-shipment-create"),
    path("seller/shipments/<int:shipment_id>/tracking/", SellerShipmentTrackingAddAPIView.as_view(), name="seller-shipment-tracking"),
    path("seller/returns/list/", SellerReturnFilterListAPIView.as_view(), name="seller-returns-list"),

    # ==================== #C CUSTOMER APIs ====================
    path("customer/shipping-methods/", CustomerShippingMethodListAPIView.as_view(), name="customer-shipping-methods"),
    path("customer/checkout/", CustomerCheckoutAPIView.as_view(), name="customer-checkout"),
    path("customer/list/", CustomerOrderFilterListAPIView.as_view(), name="customer-orders-list"),
    path("customer/<int:order_id>/", CustomerOrderDetailAPIView.as_view(), name="customer-order-detail"),
    path("customer/<int:order_id>/cancel/", CustomerOrderCancelAPIView.as_view(), name="customer-order-cancel"),
    path("customer/<int:order_id>/returns/", CustomerReturnCreateAPIView.as_view(), name="customer-order-return-create"),
]
