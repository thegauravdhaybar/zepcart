from django.db.models import QuerySet
from accounts.models import User
from cart.models import Cart, CartItem, Wishlist, WishlistItem


def get_or_create_user_cart(user: User) -> Cart:
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def get_cart_items_queryset(cart: Cart) -> QuerySet[CartItem]:
    return (
        CartItem.objects.select_related(
            "product",
            "product__seller",
            "variant",
        )
        .prefetch_related("product__images")
        .filter(cart=cart)
        .order_by("-created_at")
    )


def get_or_create_user_wishlist(user: User) -> Wishlist:
    wishlist, _ = Wishlist.objects.get_or_create(user=user)
    return wishlist


def get_wishlist_items_queryset(wishlist: Wishlist) -> QuerySet[WishlistItem]:
    return (
        WishlistItem.objects.select_related(
            "product",
            "product__seller",
            "variant",
        )
        .prefetch_related("product__images")
        .filter(wishlist=wishlist)
        .order_by("-created_at")
    )
