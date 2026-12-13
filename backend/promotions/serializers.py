from decimal import Decimal
from rest_framework import serializers

from common.storage.s3 import s3_service
from products.models import Product
from promotions.models import Coupon, FlashDeal


class CouponCreateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    title = serializers.CharField(max_length=150)
    discount_type = serializers.ChoiceField(choices=Coupon.DiscountType.choices, default=Coupon.DiscountType.PERCENTAGE)
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    max_discount_amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    min_order_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        default=Decimal("0.00"),
    )
    usage_limit_total = serializers.IntegerField(min_value=1, default=1000)
    usage_limit_per_user = serializers.IntegerField(min_value=1, default=1)
    valid_from = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    is_active = serializers.BooleanField(default=True)

    def validate_code(self, value: str) -> str:
        normalized = value.strip().upper()
        if Coupon.objects.filter(code=normalized).exists():
            raise serializers.ValidationError("A coupon with this code already exists.")
        return normalized

    def validate(self, attrs: dict) -> dict:
        if attrs["valid_until"] <= attrs["valid_from"]:
            raise serializers.ValidationError({"valid_until": "Expiry date must be after start date."})
        if attrs["discount_type"] == Coupon.DiscountType.PERCENTAGE and attrs["discount_value"] > Decimal("100.00"):
            raise serializers.ValidationError({"discount_value": "Percentage discount cannot exceed 100%."})
        return attrs


class CouponFilterListSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    is_active = serializers.BooleanField(required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class CouponOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    code = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True, allow_null=True)
    discount_type = serializers.CharField(read_only=True)
    discount_value = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    max_discount_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True, allow_null=True)
    min_order_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    usage_limit_total = serializers.IntegerField(read_only=True)
    usage_limit_per_user = serializers.IntegerField(read_only=True)
    times_used = serializers.IntegerField(read_only=True)
    valid_from = serializers.DateTimeField(read_only=True)
    valid_until = serializers.DateTimeField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class CouponApplyPreviewSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    cart_subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))


class FlashDealCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    product_id = serializers.IntegerField()
    deal_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    stock_cap = serializers.IntegerField(min_value=1, default=50)
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    is_active = serializers.BooleanField(default=True)

    def validate_product_id(self, value: int) -> int:
        if not Product.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Product does not exist or is inactive.")
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs["ends_at"] <= attrs["starts_at"]:
            raise serializers.ValidationError({"ends_at": "End time must be after start time."})
        return attrs


class FlashDealOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    original_price = serializers.DecimalField(source="product.base_price", max_digits=12, decimal_places=2, read_only=True)
    deal_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    primary_image_url = serializers.SerializerMethodField()
    stock_cap = serializers.IntegerField(read_only=True)
    sold_count = serializers.IntegerField(read_only=True)
    starts_at = serializers.DateTimeField(read_only=True)
    ends_at = serializers.DateTimeField(read_only=True)

    def get_primary_image_url(self, obj: FlashDeal) -> str | None:
        images = list(obj.product.images.all())
        if not images:
            return None
        primary = next((img for img in images if img.is_primary), images[0])
        return s3_service.get_public_url(primary.s3_key)
