from django.db.models import Q, QuerySet
from accounts.models import SellerProfile
from products.models import Product, StockAlert, StockMovement


def _base_product_queryset() -> QuerySet[Product]:
    return Product.objects.select_related(
        "seller",
        "product_type",
        "category",
        "subcategory",
        "brand",
    ).prefetch_related(
        "images",
        "variants",
        "specifications",
    )


def filter_customer_products(filters: dict) -> QuerySet[Product]:
    qs = _base_product_queryset().filter(
        is_active=True,
        moderation_status=Product.ModerationStatus.APPROVED,
        seller__verification_status=SellerProfile.VerificationStatus.APPROVED,
    )

    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(short_description__icontains=q)
            | Q(brand__name__icontains=q)
            | Q(sku__icontains=q)
        )

    if filters.get("product_type_id"):
        qs = qs.filter(product_type_id=filters["product_type_id"])
    if filters.get("category_id"):
        qs = qs.filter(category_id=filters["category_id"])
    if filters.get("subcategory_id"):
        qs = qs.filter(subcategory_id=filters["subcategory_id"])
    if filters.get("brand_id"):
        qs = qs.filter(brand_id=filters["brand_id"])
    if filters.get("seller_id"):
        qs = qs.filter(seller_id=filters["seller_id"])
    if filters.get("min_price") is not None:
        qs = qs.filter(base_price__gte=filters["min_price"])
    if filters.get("max_price") is not None:
        qs = qs.filter(base_price__lte=filters["max_price"])
    if filters.get("in_stock_only"):
        qs = qs.filter(stock_quantity__gt=0)

    sort = filters.get("sort", "newest")
    sort_map = {
        "newest": "-created_at",
        "price_asc": "base_price",
        "price_desc": "-base_price",
        "rating_desc": "-average_rating",
    }
    return qs.order_by(sort_map.get(sort, "-created_at"))


def filter_seller_products(seller: SellerProfile, filters: dict) -> QuerySet[Product]:
    qs = _base_product_queryset().filter(seller=seller)
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(sku__icontains=q))
    if filters.get("moderation_status"):
        qs = qs.filter(moderation_status=filters["moderation_status"])
    if filters.get("is_active") is not None:
        qs = qs.filter(is_active=filters["is_active"])
    if filters.get("low_stock_only"):
        qs = qs.filter(stock_quantity__lte=5)
    return qs.order_by("-created_at")


def filter_admin_products(filters: dict) -> QuerySet[Product]:
    qs = _base_product_queryset()
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(sku__icontains=q) | Q(seller__store_name__icontains=q))
    if filters.get("moderation_status"):
        qs = qs.filter(moderation_status=filters["moderation_status"])
    if filters.get("seller_id"):
        qs = qs.filter(seller_id=filters["seller_id"])
    if filters.get("product_type_id"):
        qs = qs.filter(product_type_id=filters["product_type_id"])
    return qs.order_by("-created_at")


def filter_seller_stock_movements(seller: SellerProfile, filters: dict) -> QuerySet[StockMovement]:
    qs = StockMovement.objects.select_related("product", "variant", "warehouse").filter(product__seller=seller)
    if filters.get("product_id"):
        qs = qs.filter(product_id=filters["product_id"])
    if filters.get("reason"):
        qs = qs.filter(reason=filters["reason"])
    return qs.order_by("-created_at")


def get_seller_unresolved_alerts(seller: SellerProfile) -> QuerySet[StockAlert]:
    return StockAlert.objects.select_related("product", "variant").filter(
        seller=seller,
        is_resolved=False,
    ).order_by("-created_at")
