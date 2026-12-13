from decimal import Decimal
from rest_framework import serializers

from cart.models import CartItem, WishlistItem
from common.storage.s3 import s3_service


# ==============================================================================
# #C CUSTOMER CART SERIALIZERS
# ==============================================================================
class CartItemAddSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    quantity = serializers.IntegerField(min_value=1, max_value=50, default=1)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=0, max_value=50)


class CartItemOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    product_slug = serializers.SlugField(source="product.slug", read_only=True)
    seller_id = serializers.IntegerField(source="product.seller.id", read_only=True)
    store_name = serializers.CharField(source="product.seller.store_name", read_only=True)
    variant_id = serializers.IntegerField(source="variant.id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.variant_name", read_only=True, allow_null=True)
    sku = serializers.SerializerMethodField()
    primary_image_url = serializers.SerializerMethodField()
    unit_price = serializers.SerializerMethodField()
    tax_percent = serializers.DecimalField(source="product.tax_percent", max_digits=5, decimal_places=2, read_only=True)
    quantity = serializers.IntegerField(read_only=True)
    line_subtotal = serializers.SerializerMethodField()
    available_stock = serializers.SerializerMethodField()
    is_available = serializers.SerializerMethodField()

    def get_sku(self, obj: CartItem) -> str:
        return obj.variant.sku if obj.variant else obj.product.sku

    def get_primary_image_url(self, obj: CartItem) -> str | None:
        images = list(obj.product.images.all())
        if not images:
            return None
        primary = next((img for img in images if img.is_primary), images[0])
        return s3_service.get_public_url(primary.s3_key)

    def get_unit_price(self, obj: CartItem) -> str:
        price = obj.variant.price if obj.variant else obj.product.base_price
        return f"{price:.2f}"

    def get_line_subtotal(self, obj: CartItem) -> str:
        price = obj.variant.price if obj.variant else obj.product.base_price
        return f"{(price * obj.quantity):.2f}"

    def get_available_stock(self, obj: CartItem) -> int:
        return obj.variant.stock_quantity if obj.variant else obj.product.stock_quantity

    def get_is_available(self, obj: CartItem) -> bool:
        stock = obj.variant.stock_quantity if obj.variant else obj.product.stock_quantity
        variant_ok = obj.variant.is_active if obj.variant else True
        return bool(
            obj.product.is_active
            and obj.product.moderation_status == "APPROVED"
            and variant_ok
            and stock >= obj.quantity
        )


# ==============================================================================
# #C CUSTOMER WISHLIST SERIALIZERS
# ==============================================================================
class WishlistToggleSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True, default=None)


class WishlistItemOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    product_slug = serializers.SlugField(source="product.slug", read_only=True)
    variant_id = serializers.IntegerField(source="variant.id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.variant_name", read_only=True, allow_null=True)
    primary_image_url = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)

    def get_primary_image_url(self, obj: WishlistItem) -> str | None:
        images = list(obj.product.images.all())
        if not images:
            return None
        primary = next((img for img in images if img.is_primary), images[0])
        return s3_service.get_public_url(primary.s3_key)

    def get_price(self, obj: WishlistItem) -> str:
        price = obj.variant.price if obj.variant else obj.product.base_price
        return f"{price:.2f}"

    def get_in_stock(self, obj: WishlistItem) -> bool:
        stock = obj.variant.stock_quantity if obj.variant else obj.product.stock_quantity
        return stock > 0
