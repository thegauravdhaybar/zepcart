import uuid
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from accounts.models import SellerProfile, User
from adminpanel.models import PlatformSettings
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


def _unique_slug(model_cls, text: str, max_len: int = 130) -> str:
    base = slugify(text)[:max_len] or "item"
    candidate = base
    if model_cls.objects.filter(slug=candidate).exists():
        candidate = f"{base}-{uuid.uuid4().hex[:6]}"
    return candidate


def _sync_low_stock_alert(*, product: Product, variant: ProductVariant | None = None) -> None:
    current_qty = variant.stock_quantity if variant else product.stock_quantity
    threshold = product.low_stock_threshold

    if current_qty <= threshold:
        StockAlert.objects.get_or_create(
            seller=product.seller,
            product=product,
            variant=variant,
            is_resolved=False,
            defaults={
                "current_stock": current_qty,
                "threshold": threshold,
            },
        )
        StockAlert.objects.filter(
            seller=product.seller,
            product=product,
            variant=variant,
            is_resolved=False,
        ).update(current_stock=current_qty, threshold=threshold)
    else:
        StockAlert.objects.filter(
            seller=product.seller,
            product=product,
            variant=variant,
            is_resolved=False,
        ).update(is_resolved=True, resolved_at=timezone.now(), current_stock=current_qty)


@transaction.atomic
def create_product_type(*, validated_data: dict) -> Type:
    name = validated_data["name"].strip()
    if Type.objects.filter(name__iexact=name).exists():
        raise ValidationError({"name": "A product type with this name already exists."})
    return Type.objects.create(
        name=name,
        slug=_unique_slug(Type, name),
        description=validated_data.get("description", ""),
        is_active=validated_data.get("is_active", True),
    )


@transaction.atomic
def create_category(*, validated_data: dict, actor_id: int) -> Category:
    image_file = validated_data.pop("image", None)
    s3_key = ""
    if image_file:
        s3_key = s3_service.upload_fileobj(
            file_obj=image_file,
            folder="catalog-categories",
            entity_id=actor_id,
            is_public=True,
        )
    name = validated_data["name"].strip()
    return Category.objects.create(
        product_type_id=validated_data["product_type_id"],
        name=name,
        slug=_unique_slug(Category, name),
        image_s3_key=s3_key,
        sort_order=validated_data.get("sort_order", 0),
        is_active=validated_data.get("is_active", True),
    )


@transaction.atomic
def create_subcategory(*, validated_data: dict) -> SubCategory:
    name = validated_data["name"].strip()
    return SubCategory.objects.create(
        category_id=validated_data["category_id"],
        name=name,
        slug=_unique_slug(SubCategory, name),
        is_active=validated_data.get("is_active", True),
    )


@transaction.atomic
def create_brand(*, validated_data: dict, actor_id: int) -> Brand:
    name = validated_data["name"].strip()
    if Brand.objects.filter(name__iexact=name).exists():
        raise ValidationError({"name": "Brand already exists."})
    logo_file = validated_data.pop("logo", None)
    s3_key = ""
    if logo_file:
        s3_key = s3_service.upload_fileobj(
            file_obj=logo_file,
            folder="catalog-brands",
            entity_id=actor_id,
            is_public=True,
        )
    return Brand.objects.create(
        name=name,
        slug=_unique_slug(Brand, name),
        logo_s3_key=s3_key,
        is_active=validated_data.get("is_active", True),
    )


@transaction.atomic
def create_product_attribute(*, validated_data: dict) -> ProductAttribute:
    name = validated_data["name"].strip()
    code = slugify(name).replace("-", "_")[:100] or "attr"
    return ProductAttribute.objects.create(
        product_type_id=validated_data.get("product_type_id"),
        name=name,
        code=code,
        is_filterable=validated_data.get("is_filterable", True),
    )


@transaction.atomic
def create_seller_product(*, seller: SellerProfile, validated_data: dict, actor: User) -> Product:
    image_files = validated_data.pop("images", [])
    platform_cfg = PlatformSettings.get_solo()
    initial_status = (
        Product.ModerationStatus.APPROVED
        if platform_cfg.auto_approve_products
        else Product.ModerationStatus.PENDING
    )

    uploaded_keys: list[str] = []
    try:
        product = Product.objects.create(
            seller=seller,
            product_type_id=validated_data["product_type_id"],
            category_id=validated_data.get("category_id"),
            subcategory_id=validated_data.get("subcategory_id"),
            brand_id=validated_data.get("brand_id"),
            sku=validated_data["sku"],
            title=validated_data["title"].strip(),
            slug=_unique_slug(Product, validated_data["title"], max_len=240),
            short_description=validated_data.get("short_description", ""),
            description=validated_data.get("description", ""),
            base_price=validated_data["base_price"],
            compare_at_price=validated_data.get("compare_at_price"),
            tax_percent=validated_data.get("tax_percent", 18),
            stock_quantity=validated_data.get("stock_quantity", 0),
            low_stock_threshold=validated_data.get("low_stock_threshold", 5),
            moderation_status=initial_status,
        )

        if product.stock_quantity > 0:
            StockMovement.objects.create(
                product=product,
                delta=product.stock_quantity,
                balance_after=product.stock_quantity,
                reason=StockMovement.Reason.INITIAL,
                note="Initial product creation stock",
                created_by=actor,
            )

        _sync_low_stock_alert(product=product)

        image_rows = []
        for idx, file_obj in enumerate(image_files):
            s3_key = s3_service.upload_fileobj(
                file_obj=file_obj,
                folder="products",
                entity_id=product.id,
                is_public=True,
            )
            uploaded_keys.append(s3_key)
            image_rows.append(
                ProductImage(
                    product=product,
                    s3_key=s3_key,
                    alt_text=product.title[:200],
                    is_primary=(idx == 0),
                    sort_order=idx,
                )
            )
        if image_rows:
            ProductImage.objects.bulk_create(image_rows)

        return product
    except Exception:
        if uploaded_keys:
            s3_service.delete_objects(uploaded_keys)
        raise


@transaction.atomic
def add_product_image(*, product: Product, validated_data: dict) -> ProductImage:
    if validated_data.get("is_primary") or not product.images.exists():
        product.images.filter(is_primary=True).update(is_primary=False)
        validated_data["is_primary"] = True

    image_file = validated_data.pop("image")
    s3_key = s3_service.upload_fileobj(
        file_obj=image_file,
        folder="products",
        entity_id=product.id,
        is_public=True,
    )
    return ProductImage.objects.create(
        product=product,
        variant_id=validated_data.get("variant_id"),
        s3_key=s3_key,
        alt_text=validated_data.get("alt_text") or product.title[:200],
        is_primary=validated_data.get("is_primary", False),
        sort_order=validated_data.get("sort_order", 0),
    )


@transaction.atomic
def create_product_variant(*, product: Product, validated_data: dict, actor: User) -> ProductVariant:
    variant = ProductVariant.objects.create(
        product=product,
        sku=validated_data["sku"],
        variant_name=validated_data["variant_name"].strip(),
        attributes_json=validated_data.get("attributes_json", {}),
        price=validated_data["price"],
        compare_at_price=validated_data.get("compare_at_price"),
        stock_quantity=validated_data.get("stock_quantity", 0),
    )
    # Recalculate parent product stock from active variants
    total_variant_stock = (
        product.variants.filter(is_active=True).aggregate(total=Sum("stock_quantity"))["total"] or 0
    )
    product.stock_quantity = total_variant_stock
    product.save(update_fields=["stock_quantity", "updated_at"])

    if variant.stock_quantity > 0:
        StockMovement.objects.create(
            product=product,
            variant=variant,
            delta=variant.stock_quantity,
            balance_after=variant.stock_quantity,
            reason=StockMovement.Reason.INITIAL,
            note=f"Initial stock for variant {variant.variant_name}",
            created_by=actor,
        )
    _sync_low_stock_alert(product=product, variant=variant)
    return variant


@transaction.atomic
def upsert_product_specification(*, product: Product, validated_data: dict) -> ProductSpecification:
    spec, _ = ProductSpecification.objects.update_or_create(
        product=product,
        name=validated_data["name"].strip(),
        defaults={
            "attribute_id": validated_data.get("attribute_id"),
            "value": validated_data["value"].strip(),
            "sort_order": validated_data.get("sort_order", 0),
        },
    )
    return spec


@transaction.atomic
def create_seller_warehouse(*, seller: SellerProfile, validated_data: dict) -> Warehouse:
    code = validated_data["code"].strip().upper()
    if Warehouse.objects.filter(seller=seller, code=code).exists():
        raise ValidationError({"code": "Warehouse code already exists for this seller."})
    if validated_data.get("is_default") or not Warehouse.objects.filter(seller=seller).exists():
        Warehouse.objects.filter(seller=seller, is_default=True).update(is_default=False)
        validated_data["is_default"] = True

    return Warehouse.objects.create(
        seller=seller,
        name=validated_data["name"].strip(),
        code=code,
        city=validated_data["city"].strip(),
        state=validated_data["state"].strip(),
        postal_code=validated_data["postal_code"].strip(),
        is_default=validated_data.get("is_default", False),
    )


@transaction.atomic
def adjust_inventory_stock(
    *,
    seller: SellerProfile,
    validated_data: dict,
    actor: User,
) -> StockMovement:
    product = Product.objects.select_for_update().filter(
        id=validated_data["product_id"],
        seller=seller,
    ).first()
    if not product:
        raise ValidationError({"product_id": "Product not found for this seller."})

    variant = None
    if validated_data.get("variant_id"):
        variant = ProductVariant.objects.select_for_update().filter(
            id=validated_data["variant_id"],
            product=product,
        ).first()
        if not variant:
            raise ValidationError({"variant_id": "Variant does not belong to this product."})

    warehouse = None
    if validated_data.get("warehouse_id"):
        warehouse = Warehouse.objects.filter(id=validated_data["warehouse_id"], seller=seller).first()
        if not warehouse:
            raise ValidationError({"warehouse_id": "Invalid warehouse for this seller."})

    delta = validated_data["delta"]
    if variant:
        new_qty = variant.stock_quantity + delta
        if new_qty < 0:
            raise ValidationError({"delta": f"Insufficient variant stock. Current stock: {variant.stock_quantity}."})
        variant.stock_quantity = new_qty
        variant.save(update_fields=["stock_quantity", "updated_at"])

        total_variant_stock = (
            product.variants.filter(is_active=True).aggregate(total=Sum("stock_quantity"))["total"] or 0
        )
        product.stock_quantity = total_variant_stock
        product.save(update_fields=["stock_quantity", "updated_at"])
        balance_after = variant.stock_quantity
    else:
        new_qty = product.stock_quantity + delta
        if new_qty < 0:
            raise ValidationError({"delta": f"Insufficient product stock. Current stock: {product.stock_quantity}."})
        product.stock_quantity = new_qty
        product.save(update_fields=["stock_quantity", "updated_at"])
        balance_after = product.stock_quantity

    movement = StockMovement.objects.create(
        product=product,
        variant=variant,
        warehouse=warehouse,
        delta=delta,
        balance_after=balance_after,
        reason=validated_data["reason"],
        note=validated_data.get("note", ""),
        created_by=actor,
    )
    _sync_low_stock_alert(product=product, variant=variant)
    return movement
