from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView

from accounts.models import User
from adminpanel.services import record_audit_log
from cart.models import Cart, CartItem, Wishlist, WishlistItem
from cart.selectors import get_or_create_user_cart, get_or_create_user_wishlist
from cart.serializers import CartItemAddSerializer, CartItemUpdateSerializer, WishlistToggleSerializer
from cart.services import (
    add_item_to_cart,
    build_cart_summary,
    build_wishlist_summary,
    toggle_wishlist_item,
    update_cart_item_quantity,
)
from common.permissions import IsAdminOrSuperAdmin, IsCustomer, IsSuperAdmin
from common.responses import api_response


# ==============================================================================
# #SA SUPERADMIN CART SUPPORT APIs
# ==============================================================================
class SuperAdminClearUserCartAPIView(APIView):
    """#SA Superadmin clears a customer's cart for support/compliance."""
    permission_classes = [IsSuperAdmin]

    def delete(self, request, user_id: int):
        target_user = get_object_or_404(User, id=user_id)
        cart = get_or_create_user_cart(target_user)
        deleted_count, _ = cart.items.all().delete()
        record_audit_log(
            request=request,
            action="SUPERADMIN_CLEAR_USER_CART",
            target_model="cart.Cart",
            target_id=cart.id,
            summary=f"Cleared {deleted_count} item(s) from {target_user.email}'s cart",
        )
        return api_response(message=f"Removed {deleted_count} item(s) from user cart.")


# ==============================================================================
# #A ADMIN CART & WISHLIST ANALYTICS APIs
# ==============================================================================
class AdminCartStatsAPIView(APIView):
    """#A Admin overview of active carts and wishlists."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        data = {
            "total_carts": Cart.objects.count(),
            "active_cart_items": CartItem.objects.count(),
            "total_wishlists": Wishlist.objects.count(),
            "total_wishlist_items": WishlistItem.objects.count(),
        }
        return api_response(message="Cart & wishlist stats retrieved.", data=data)


# ==============================================================================
# #C CUSTOMER CART & WISHLIST APIs
# ==============================================================================
class CustomerCartDetailAPIView(APIView):
    """#C Get full customer cart with live prices, stock flags & totals."""
    permission_classes = [IsCustomer]

    def get(self, request):
        return api_response(data=build_cart_summary(request.user))


class CustomerCartItemAddAPIView(APIView):
    """#C Add a product/variant to the customer's cart."""
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = CartItemAddSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid cart item payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        summary = add_item_to_cart(
            user=request.user,
            product_id=serializer.validated_data["product_id"],
            variant_id=serializer.validated_data.get("variant_id"),
            quantity=serializer.validated_data["quantity"],
        )
        return api_response(message="Item added to cart.", data=summary, status_code=status.HTTP_201_CREATED)


class CustomerCartItemDetailAPIView(APIView):
    """#C Update quantity (PATCH) or remove a specific item (DELETE) from cart."""
    permission_classes = [IsCustomer]

    def patch(self, request, item_id: int):
        serializer = CartItemUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid quantity.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        summary = update_cart_item_quantity(
            user=request.user,
            item_id=item_id,
            quantity=serializer.validated_data["quantity"],
        )
        return api_response(message="Cart updated.", data=summary)

    def delete(self, request, item_id: int):
        summary = update_cart_item_quantity(user=request.user, item_id=item_id, quantity=0)
        return api_response(message="Item removed from cart.", data=summary)


class CustomerCartClearAPIView(APIView):
    """#C Remove all items from the customer's cart."""
    permission_classes = [IsCustomer]

    def delete(self, request):
        cart = get_or_create_user_cart(request.user)
        cart.items.all().delete()
        return api_response(message="Cart cleared.", data=build_cart_summary(request.user))


class CustomerCartValidateAPIView(APIView):
    """#C Pre-checkout live stock & price validation check."""
    permission_classes = [IsCustomer]

    def post(self, request):
        summary = build_cart_summary(request.user)
        if summary["total_items"] == 0:
            return api_response(
                success=False,
                message="Your cart is empty.",
                data=summary,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if summary["has_unavailable_items"]:
            return api_response(
                success=False,
                message="Some items in your cart are out of stock or unavailable.",
                data=summary,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return api_response(message="Cart is valid and ready for checkout.", data=summary)


class CustomerWishlistDetailAPIView(APIView):
    """#C Retrieve customer wishlist and item count."""
    permission_classes = [IsCustomer]

    def get(self, request):
        return api_response(data=build_wishlist_summary(request.user))


class CustomerWishlistToggleAPIView(APIView):
    """#C Add or remove an item from customer wishlist."""
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = WishlistToggleSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid wishlist payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        summary = toggle_wishlist_item(
            user=request.user,
            product_id=serializer.validated_data["product_id"],
            variant_id=serializer.validated_data.get("variant_id"),
        )
        return api_response(message="Wishlist updated.", data=summary)


class CustomerWishlistMoveToCartAPIView(APIView):
    """#C Move a saved wishlist item directly into the cart."""
    permission_classes = [IsCustomer]

    def post(self, request, item_id: int):
        wishlist = get_or_create_user_wishlist(request.user)
        w_item = get_object_or_404(WishlistItem, id=item_id, wishlist=wishlist)
        cart_summary = add_item_to_cart(
            user=request.user,
            product_id=w_item.product_id,
            variant_id=w_item.variant_id,
            quantity=1,
        )
        w_item.delete()
        return api_response(
            message="Item moved from wishlist to cart.",
            data={
                "cart": cart_summary,
                "wishlist": build_wishlist_summary(request.user),
            },
        )
