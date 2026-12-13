from django.db.models import Q, QuerySet
from django.utils import timezone
from promotions.models import Coupon, FlashDeal


def filter_coupons(filters: dict, seller=None) -> QuerySet[Coupon]:
    qs = Coupon.objects.select_related("seller").order_by("-created_at")
    if seller is not None:
        qs = qs.filter(seller=seller)
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(title__icontains=q))
    if filters.get("is_active") is not None:
        qs = qs.filter(is_active=filters["is_active"])
    return qs


def get_live_flash_deals() -> QuerySet[FlashDeal]:
    now = timezone.now()
    return (
        FlashDeal.objects.select_related("product", "product__seller")
        .prefetch_related("product__images")
        .filter(
            is_active=True,
            starts_at__lte=now,
            ends_at__gte=now,
            product__is_active=True,
            product__moderation_status="APPROVED",
        )
        .order_by("ends_at")
    )
