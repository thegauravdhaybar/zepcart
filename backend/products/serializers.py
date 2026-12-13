from decimal import Decimal
from rest_framework import serializers

from common.storage.s3 import s3_service
from products.models import (
    Brand,
    Category,
    Product,
    ProductAttribute,
    ProductImage,
    ProductSpecification,
    ProductVariant,
    StockAlert,
    StockMovement,
    SubCategory,
    Type,
    Warehouse,
)


# ==============================================================================
# CATALOG MASTER DATA SERIALIZERS (#A Write / #C #S Read)
# ==============================================================================
class TypeCreateUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    is_active = serializers.BooleanField(default=True)


class TypeOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    slug = serializers.SlugField(read_only=True)
    description = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class SubCategoryOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    category_id = serializers.IntegerField(source="category.id", read_only=True)
    name = serializers.CharField(read_only=True)
    slug = serializers.SlugField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class CategoryCreateSerializer(serializers.Serializer):
    product_type_id = serializers.IntegerField()
    name = serializers.CharField(max_length=120)
    image = serializers.ImageField(required=False, allow_null=True)
    sort_order = serializers.IntegerField(min_value=0, default=0)
    is_active = serializers.BooleanField(default=True)

    def validate_product_type_id(self, value: int) -> int:
        if not Type.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Invalid or inactive product type.")
        return value


class CategoryOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_type_id = serializers.IntegerField(source="product_type.id", read_only=True)
    product_type_name = serializers.CharField(source="product_type.name", read_only=True)
    name = serializers.CharField(read_only=True)
    slug = serializers.SlugField(read_only=True)
    image_url = serializers.SerializerMethodField()
    sort_order = serializers.IntegerField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    subcategories = SubCategoryOutputSerializer(many=True, read_only=True)

    def get_image_url(self, obj: Category) -> str | None:
        return s3_service.get_public_url(obj.image_s3_key)


class SubCategoryCreateSerializer(serializers.Serializer):
    category_id = serializers.IntegerField()
    name = serializers.CharField(max_length=120)
    is_active = serializers.BooleanField(default=True)

    def validate_category_id(self, value: int) -> int:
        if not Category.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Invalid or inactive category.")
        return value


class BrandCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    logo = serializers.ImageField(required=False, allow_null=True)
    is_active = serializers.BooleanField(default=True)


class BrandOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    slug = serializers.SlugField(read_only=True)
    logo_url = serializers.SerializerMethodField()
    is_active = serializers.BooleanField(read_only=True)

    def get_logo_url(self, obj: Brand) -> str | None:
        return s3_service.get_public_url(obj.logo_s3_key)


class ProductAttributeCreateSerializer(serializers.Serializer):
    product_type_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    name = serializers.CharField(max_length=100)
    is_filterable = serializers.BooleanField(default=True)

    def validate_product_type_id(self, value: int | None) -> int | None:
        if value is not None and not Type.objects.filter(id=value).exists():
            raise serializers.ValidationError("Invalid product type.")
        return value


class ProductAttributeOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_type_id = serializers.IntegerField(source="product_type.id", read_only=True, allow_null=True)
    name = serializers.CharField(read_only=True)
    code = serializers.SlugField(read_only=True)
    is_filterable = serializers.BooleanField(read_only=True)


# ==============================================================================
# PRODUCT MEDIA, VARIANTS, SPECS & OUTPUT SERIALIZERS
# ==============================================================================
class ProductImageOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    variant_id = serializers.IntegerField(source="variant.id", read_only=True, allow_null=True)
    s3_key = serializers.CharField(read_only=True)
    image_url = serializers.SerializerMethodField()
    alt_text = serializers.CharField(read_only=True)
    is_primary = serializers.BooleanField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)

    def get_image_url(self, obj: ProductImage) -> str | None:
        return s3_service.get_public_url(obj.s3_key)


class ProductVariantOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    sku = serializers.CharField(read_only=True)
    variant_name = serializers.CharField(read_only=True)
    attributes_json = serializers.JSONField(read_only=True)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    compare_at_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True, allow_null=True)
    stock_quantity = serializers.IntegerField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class ProductSpecificationOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    attribute_id = serializers.IntegerField(source="attribute.id", read_only=True, allow_null=True)
    name = serializers.CharField(read_only=True)
    value = serializers.CharField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)


class ProductOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True)
    store_name = serializers.CharField(source="seller.store_name", read_only=True)
    product_type = TypeOutputSerializer(read_only=True)
    category_id = serializers.IntegerField(source="category.id", read_only=True, allow_null=True)
    category_name = serializers.CharField(source="category.name", read_only=True, allow_null=True)
    subcategory_id = serializers.IntegerField(source="subcategory.id", read_only=True, allow_null=True)
    brand_id = serializers.IntegerField(source="brand.id", read_only=True, allow_null=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True, allow_null=True)
    sku = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)
    slug = serializers.SlugField(read_only=True)
    short_description = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    compare_at_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True, allow_null=True)
    tax_percent = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    stock_quantity = serializers.IntegerField(read_only=True)
    low_stock_threshold = serializers.IntegerField(read_only=True)
    in_stock = serializers.SerializerMethodField()
    moderation_status = serializers.CharField(read_only=True)
    moderation_note = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    average_rating = serializers.DecimalField(max_digits=3, decimal_places=2, read_only=True)
    review_count = serializers.IntegerField(read_only=True)
    images = ProductImageOutputSerializer(many=True, read_only=True)
    variants = ProductVariantOutputSerializer(many=True, read_only=True)
    specifications = ProductSpecificationOutputSerializer(many=True, read_only=True)
    created_at = serializers.DateTimeField(read_only=True)

    def get_in_stock(self, obj: Product) -> bool:
        return obj.stock_quantity > 0


# ==============================================================================
# #S SELLER PRODUCT & INVENTORY INPUT SERIALIZERS
# ==============================================================================
class ProductCreateSerializer(serializers.Serializer):
    product_type_id = serializers.IntegerField()
    category_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    subcategory_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    brand_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    sku = serializers.CharField(max_length=64)
    title = serializers.CharField(max_length=255)
    short_description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    description = serializers.CharField(required=False, allow_blank=True, default="")
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    compare_at_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    tax_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
        default=Decimal("18.00"),
    )
    stock_quantity = serializers.IntegerField(min_value=0, default=0)
    low_stock_threshold = serializers.IntegerField(min_value=1, default=5)
    images = serializers.ListField(
        child=serializers.ImageField(),
        required=False,
        allow_empty=True,
        max_length=8,
    )

    def validate_product_type_id(self, value: int) -> int:
        if not Type.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Invalid or inactive product type.")
        return value

    def validate_category_id(self, value: int | None) -> int | None:
        if value is not None and not Category.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Invalid or inactive category.")
        return value

    def validate_subcategory_id(self, value: int | None) -> int | None:
        if value is not None and not SubCategory.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Invalid or inactive subcategory.")
        return value

    def validate_brand_id(self, value: int | None) -> int | None:
        if value is not None and not Brand.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Invalid or inactive brand.")
        return value

    def validate_sku(self, value: str) -> str:
        normalized = value.strip().upper()
        if Product.objects.filter(sku=normalized).exists():
            raise serializers.ValidationError("A product with this SKU already exists.")
        return normalized

    def validate(self, attrs: dict) -> dict:
        compare_at = attrs.get("compare_at_price")
        if compare_at is not None and compare_at < attrs["base_price"]:
            raise serializers.ValidationError(
                {"compare_at_price": "Compare-at price must be greater than or equal to base price."}
            )
        return attrs


class ProductUpdateSerializer(serializers.Serializer):
    category_id = serializers.IntegerField(required=False, allow_null=True)
    subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    brand_id = serializers.IntegerField(required=False, allow_null=True)
    title = serializers.CharField(max_length=255, required=False)
    short_description = serializers.CharField(max_length=500, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)
    compare_at_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
    )
    tax_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
        required=False,
    )
    low_stock_threshold = serializers.IntegerField(min_value=1, required=False)
    is_active = serializers.BooleanField(required=False)


class ProductImageUploadSerializer(serializers.Serializer):
    image = serializers.ImageField()
    variant_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    alt_text = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    is_primary = serializers.BooleanField(default=False)
    sort_order = serializers.IntegerField(min_value=0, default=0)


class ProductVariantCreateSerializer(serializers.Serializer):
    sku = serializers.CharField(max_length=64)
    variant_name = serializers.CharField(max_length=150)
    attributes_json = serializers.JSONField(required=False, default=dict)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    compare_at_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )
    stock_quantity = serializers.IntegerField(min_value=0, default=0)

    def validate_sku(self, value: str) -> str:
        normalized = value.strip().upper()
        if ProductVariant.objects.filter(sku=normalized).exists():
            raise serializers.ValidationError("A product variant with this SKU already exists.")
        return normalized


class ProductVariantUpdateSerializer(serializers.Serializer):
    variant_name = serializers.CharField(max_length=150, required=False)
    attributes_json = serializers.JSONField(required=False)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"), required=False)
    compare_at_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
    )
    is_active = serializers.BooleanField(required=False)


class ProductSpecificationUpsertSerializer(serializers.Serializer):
    attribute_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    name = serializers.CharField(max_length=100)
    value = serializers.CharField(max_length=255)
    sort_order = serializers.IntegerField(min_value=0, default=0)


class WarehouseCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    code = serializers.CharField(max_length=40)
    city = models.CharField(max_length=100) if False else serializers.CharField(max_length=100)
    state = serializers.CharField(max_length=100)
    postal_code = serializers.CharField(max_length=20)
    is_default = serializers.BooleanField(default=False)


class WarehouseOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    city = serializers.CharField(read_only=True)
    state = serializers.CharField(read_only=True)
    postal_code = serializers.CharField(read_only=True)
    is_default = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class StockAdjustInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    variant_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    warehouse_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    delta = serializers.IntegerField()
    reason = serializers.ChoiceField(
        choices=[
            StockMovement.Reason.RESTOCK,
            StockMovement.Reason.ADJUSTMENT,
            StockMovement.Reason.RETURN_RESTOCK,
        ],
        default=StockMovement.Reason.ADJUSTMENT,
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")

    def validate_delta(self, value: int) -> int:
        if value == 0:
            raise serializers.ValidationError("Stock adjustment delta cannot be zero.")
        return value


class StockMovementFilterInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(required=False, allow_null=True)
    reason = serializers.ChoiceField(choices=StockMovement.Reason.choices, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class StockMovementOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    variant_id = serializers.IntegerField(source="variant.id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.variant_name", read_only=True, allow_null=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True, allow_null=True)
    delta = serializers.IntegerField(read_only=True)
    balance_after = serializers.IntegerField(read_only=True)
    reason = serializers.CharField(read_only=True)
    reference_id = serializers.CharField(read_only=True)
    note = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


class StockAlertOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    variant_id = serializers.IntegerField(source="variant.id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.variant_name", read_only=True, allow_null=True)
    current_stock = serializers.IntegerField(read_only=True)
    threshold = serializers.IntegerField(read_only=True)
    is_resolved = serializers.BooleanField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


# ==============================================================================
# FILTER LIST INPUT SERIALIZERS (#C, #S, #A)
# ==============================================================================
class CustomerProductFilterListSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    product_type_id = serializers.IntegerField(required=False, allow_null=True)
    category_id = serializers.IntegerField(required=False, allow_null=True)
    subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    brand_id = serializers.IntegerField(required=False, allow_null=True)
    seller_id = serializers.IntegerField(required=False, allow_null=True)
    min_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    max_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    in_stock_only = serializers.BooleanField(default=False)
    sort = serializers.ChoiceField(
        choices=["newest", "price_asc", "price_desc", "rating_desc"],
        default="newest",
    )
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class SellerProductFilterListSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    moderation_status = serializers.ChoiceField(
        choices=Product.ModerationStatus.choices,
        required=False,
        allow_null=True,
    )
    is_active = serializers.BooleanField(required=False, allow_null=True)
    low_stock_only = serializers.BooleanField(default=False)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class AdminProductFilterListSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    moderation_status = serializers.ChoiceField(
        choices=Product.ModerationStatus.choices,
        required=False,
        allow_null=True,
    )
    seller_id = serializers.IntegerField(required=False, allow_null=True)
    product_type_id = serializers.IntegerField(required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class AdminProductModerationSerializer(serializers.Serializer):
    moderation_status = serializers.ChoiceField(
        choices=[
            Product.ModerationStatus.APPROVED,
            Product.ModerationStatus.REJECTED,
            Product.ModerationStatus.SUSPENDED,
        ]
    )
    moderation_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict) -> dict:
        if attrs["moderation_status"] in {
            Product.ModerationStatus.REJECTED,
            Product.ModerationStatus.SUSPENDED,
        } and not attrs.get("moderation_note", "").strip():
            raise serializers.ValidationError(
                {"moderation_note": "A moderation note is required when rejecting or suspending a product."}
            )
        return attrs
