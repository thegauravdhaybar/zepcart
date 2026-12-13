from django.urls import path
from cart.views import (
    AdminCartStatsAPIView,
    CustomerCartClearAPIView,
    CustomerCartDetailAPIView,
    CustomerCartItemAddAPIView,
    CustomerCartItemDetailAPIView,
    CustomerCartValidateAPIView,
    CustomerWishlistDetailAPIView,
    CustomerWishlistMoveToCartAPIView,
    CustomerWishlistToggleAPIView,
    SuperAdminClearUserCartAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/users/<int:user_id>/clear/", SuperAdminClearUserCartAPIView.as_view(), name="sa-clear-user-cart"),

    # ==================== #A ADMIN APIs ====================
    path("admin/stats/", AdminCartStatsAPIView.as_view(), name="admin-cart-stats"),

    # ==================== #C CUSTOMER APIs ====================
    path("customer/", CustomerCartDetailAPIView.as_view(), name="customer-cart-detail"),
    path("customer/items/", CustomerCartItemAddAPIView.as_view(), name="customer-cart-add"),
    path("customer/items/<int:item_id>/", CustomerCartItemDetailAPIView.as_view(), name="customer-cart-item-detail"),
    path("customer/clear/", CustomerCartClearAPIView.as_view(), name="customer-cart-clear"),
    path("customer/validate/", CustomerCartValidateAPIView.as_view(), name="customer-cart-validate"),
    path("customer/wishlist/", CustomerWishlistDetailAPIView.as_view(), name="customer-wishlist-detail"),
    path("customer/wishlist/toggle/", CustomerWishlistToggleAPIView.as_view(), name="customer-wishlist-toggle"),
    path("customer/wishlist/<int:item_id>/move-to-cart/", CustomerWishlistMoveToCartAPIView.as_view(), name="customer-wishlist-move-to-cart"),
]
