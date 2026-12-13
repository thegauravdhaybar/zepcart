from decimal import Decimal
from django.db import transaction
from rest_framework.exceptions import ValidationError

from accounts.models import SellerProfile, User
from cart.models import Cart, CartItem, WishlistItem
from cart.selectors import (
    get_cart_items_queryset,
    get_or_create_user_cart,
    get_or_create_user_wishlist,
    get_wishlist_items_queryset,
)
from cart.serializers import CartItemOutputSerializer, WishlistItemOutputSerializer
from products.models import Product, ProductVariant


def _validate_purchasable_item(product_id: int, variant_id: int | None, requested_qty: int) -> tuple[Product, ProductVariant | None]:
    product = Product.objects.select_related("seller").filter(
        id=product_id,
        is_active=True,
        moderation_status=Product.ModerationStatus.APPROVED,
        seller__verification_status=SellerProfile.VerificationStatus.APPROVED,
    ).first()
    if not product:
        raise ValidationError({"product_id": "Product is unavailable or not approved."})

    variant = None
    if variant_id is not None:
        variant = ProductVariant.objects.filter(id=variant_id, product=product, is_active=True).first()
        if not variant:
            raise ValidationError({"variant_id": "Selected product variant is unavailable."})
        available = variant.stock_quantity
    else:
        available = product.stock_quantity

    if available < requested_qty:
        raise ValidationError({"quantity": f"Only {available} unit(s) available in stock."})

    return product, variant


def build_cart_summary(user: User) -> dict:
    cart = get_or_create_user_cart(user)
    items = list(get_cart_items_queryset(cart))

    subtotal = Decimal("0.00")
    estimated_tax = Decimal("0.00")
    total_units = 0
    has_unavailable_items = False

    for item in items:
        unit_price = item.variant.price if item.variant else item.product.base_price
        line_sub = unit_price * item.quantity
        line_tax = (line_sub * item.product.tax_percent / Decimal("100.00")).quantize(Decimal("0.01"))
        subtotal += line_sub
        estimated_tax += line_tax
        total_units += item.quantity

        stock = item.variant.stock_quantity if item.variant else item.product.stock_quantity
        if not item.product.is_active or item.product.moderation_status != "APPROVED" or stock < item.quantity:
            has_unavailable_items = True

    return {
        "cart_id": cart.id,
        "total_items": len(items),
        "total_units": total_units,
        "subtotal": f"{subtotal:.2f}",
        "estimated_tax": f"{estimated_tax:.2f}",
        "estimated_total": f"{(subtotal + estimated_tax):.2f}",
        "has_unavailable_items": has_unavailable_items,
        "items": CartItemOutputSerializer(items, many=True).data,
    }


@transaction.atomic
def add_item_to_cart(*, user: User, product_id: int, variant_id: int | None, quantity: int) -> dict:
    cart = get_or_create_user_cart(user)
    existing = CartItem.objects.filter(cart=cart, product_id=product_id, variant_id=variant_id).first()
    new_qty = (existing.quantity + quantity) if existing else quantity

    product, variant = _validate_purchasable_item(product_id, variant_id, new_qty)
    if existing:
        existing.quantity = new_qty
        existing.save(update_fields=["quantity", "updated_at"])
    else:
        CartItem.objects.create(cart=cart, product=product, variant=variant, quantity=new_qty)

    return build_cart_summary(user)


@transaction.atomic
def update_cart_item_quantity(*, user: User, item_id: int, quantity: int) -> dict:
    cart = get_or_create_user_cart(user)
    item = CartItem.objects.filter(id=item_id, cart=cart).first()
    if not item:
        raise ValidationError({"item_id": "Cart item not found."})

    if quantity == 0:
        item.delete()
        return build_cart_summary(user)

    _validate_purchasable_item(item.product_id, item.variant_id, quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return build_cart_summary(user)


def build_wishlist_summary(user: User) -> dict:
    wishlist = get_or_create_user_wishlist(user)
    items = list(get_wishlist_items_queryset(wishlist))
    return {
        "wishlist_id": wishlist.id,
        "count": len(items),
        "items": WishlistItemOutputSerializer(items, many=True).data,
    }


@transaction.atomic
def toggle_wishlist_item(*, user: User, product_id: int, variant_id: int | None) -> dict:
    product = Product.objects.filter(
        id=product_id,
        is_active=True,
        moderation_status=Product.ModerationStatus.APPROVED,
    ).first()
    if not product:
        raise ValidationError({"product_id": "Product not found or inactive."})

    if variant_id is not None and not ProductVariant.objects.filter(id=variant_id, product=product).exists():
        raise ValidationError({"variant_id": "Variant does not belong to this product."})

    wishlist = get_or_create_user_wishlist(user)
    existing = WishlistItem.objects.filter(wishlist=wishlist, product=product, variant_id=variant_id).first()
    if existing:
        existing.delete()
        wishlisted = False
    else:
        WishlistItem.objects.create(wishlist=wishlist, product=product, variant_id=variant_id)
        wishlisted = True

    summary = build_wishlist_summary(user)
    summary["wishlisted"] = wishlisted
    return summary
