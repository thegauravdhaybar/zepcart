from decimal import Decimal
from django.conf import settings
from django.db import models


# ==============================================================================
# CATALOG MASTER DATA (Preserves products.Type as core catalog module)
# ==============================================================================
class Type(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.CharField(max_length=300, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products_type"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Category(models.Model):
    product_type = models.ForeignKey(
        Type,
        on_delete=models.PROTECT,
        related_name="categories",
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=150, unique=True)
    image_s3_key = models.CharField(max_length=512, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products_category"
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["product_type", "name"], name="uq_category_type_name"),
        ]

    def __str__(self) -> str:
        return f"{self.product_type.name} > {self.name}"


class SubCategory(models.Model):
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="subcategories",
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=150, unique=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products_subcategory"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["category", "name"], name="uq_subcategory_cat_name"),
        ]

    def __str__(self) -> str:
        return f"{self.category.name} > {self.name}"


class Brand(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    logo_s3_key = models.CharField(max_length=512, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products_brand"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ProductAttribute(models.Model):
    product_type = models.ForeignKey(
        Type,
        on_delete=models.CASCADE,
        related_name="attributes",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=110)
    is_filterable = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "products_attribute"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["product_type", "code"], name="uq_attr_type_code"),
        ]

    def __str__(self) -> str:
        return self.name


# ==============================================================================
# PRODUCTS, VARIANTS, MEDIA & SPECIFICATIONS
# ==============================================================================
class Product(models.Model):
    class ModerationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"

    seller = models.ForeignKey(
        "accounts.SellerProfile",
        on_delete=models.CASCADE,
        related_name="products",
    )
    product_type = models.ForeignKey(
        Type,
        on_delete=models.PROTECT,
        related_name="products",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
        null=True,
        blank=True,
    )
    subcategory = models.ForeignKey(
        SubCategory,
        on_delete=models.SET_NULL,
        related_name="products",
        null=True,
        blank=True,
    )
    brand = models.ForeignKey(
        Brand,
        on_delete=models.SET_NULL,
        related_name="products",
        null=True,
        blank=True,
    )
    sku = models.CharField(max_length=64, unique=True, db_index=True)
    title = models.CharField(max_length=255, db_index=True)
    slug = models.SlugField(max_length=280, unique=True)
    short_description = models.CharField(max_length=500, blank=True, default="")
    description = models.TextField(blank=True, default="")
    base_price = models.DecimalField(max_digits=12, decimal_places=2)
    compare_at_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("18.00"))
    stock_quantity = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    moderation_status = models.CharField(
        max_length=20,
        choices=ModerationStatus.choices,
        default=ModerationStatus.PENDING,
        db_index=True,
    )
    moderation_note = models.CharField(max_length=500, blank=True, default="")
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderated_products",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    average_rating = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("0.00"))
    review_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products_product"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["seller", "is_active"]),
            models.Index(fields=["product_type", "moderation_status", "is_active"]),
            models.Index(fields=["category", "moderation_status", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.sku})"


class ProductVariant(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
    )
    sku = models.CharField(max_length=64, unique=True, db_index=True)
    variant_name = models.CharField(max_length=150)  # e.g., "Black / Size 9"
    attributes_json = models.JSONField(default=dict, blank=True)  # e.g., {"color": "Black", "size": "9"}
    price = models.DecimalField(max_digits=12, decimal_places=2)
    compare_at_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    stock_quantity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products_variant"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.product.title} - {self.variant_name}"


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images",
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="images",
    )
    s3_key = models.CharField(max_length=512)
    alt_text = models.CharField(max_length=200, blank=True, default="")
    is_primary = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "products_product_image"
        ordering = ["sort_order", "id"]


class ProductSpecification(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="specifications",
    )
    attribute = models.ForeignKey(
        ProductAttribute,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="product_values",
    )
    name = models.CharField(max_length=100)
    value = models.CharField(max_length=255)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "products_specification"
        ordering = ["sort_order", "id"]


# ==============================================================================
# INVENTORY, WAREHOUSES & LOW-STOCK ALERTS
# ==============================================================================
class Warehouse(models.Model):
    seller = models.ForeignKey(
        "accounts.SellerProfile",
        on_delete=models.CASCADE,
        related_name="warehouses",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=40)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "products_warehouse"
        ordering = ["-is_default", "name"]
        constraints = [
            models.UniqueConstraint(fields=["seller", "code"], name="uq_seller_warehouse_code"),
        ]

    def __str__(self) -> str:
        return f"{self.seller.store_name} - {self.name} ({self.code})"


class StockMovement(models.Model):
    class Reason(models.TextChoices):
        INITIAL = "INITIAL", "Initial Stock"
        RESTOCK = "RESTOCK", "Seller Restock"
        ADJUSTMENT = "ADJUSTMENT", "Manual Adjustment"
        ORDER_RESERVED = "ORDER_RESERVED", "Order Reserved"
        ORDER_RELEASED = "ORDER_RELEASED", "Order Cancelled / Released"
        RETURN_RESTOCK = "RETURN_RESTOCK", "Customer Return Restocked"

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="stock_movements",
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    delta = models.IntegerField()
    balance_after = models.PositiveIntegerField()
    reason = models.CharField(max_length=25, choices=Reason.choices, default=Reason.ADJUSTMENT)
    reference_id = models.CharField(max_length=80, blank=True, default="")
    note = models.CharField(max_length=300, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "products_stock_movement"
        ordering = ["-created_at"]


class StockAlert(models.Model):
    seller = models.ForeignKey(
        "accounts.SellerProfile",
        on_delete=models.CASCADE,
        related_name="stock_alerts",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="stock_alerts",
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="stock_alerts",
    )
    current_stock = models.PositiveIntegerField()
    threshold = models.PositiveIntegerField()
    is_resolved = models.BooleanField(default=False, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "products_stock_alert"
        ordering = ["is_resolved", "-created_at"]
