from django.db.models import QuerySet
from reviews.models import Notification, ProductReview


def filter_product_reviews(product_id: int, rating: int | None = None) -> QuerySet[ProductReview]:
    qs = (
        ProductReview.objects.select_related("customer", "product")
        .prefetch_related("images")
        .filter(product_id=product_id, moderation_status=ProductReview.ModerationStatus.APPROVED)
    )
    if rating:
        qs = qs.filter(rating=rating)
    return qs.order_by("-created_at")


def filter_admin_reviews(filters: dict) -> QuerySet[ProductReview]:
    qs = ProductReview.objects.select_related("customer", "product").prefetch_related("images").order_by("-created_at")
    if filters.get("moderation_status"):
        qs = qs.filter(moderation_status=filters["moderation_status"])
    if filters.get("product_id"):
        qs = qs.filter(product_id=filters["product_id"])
    return qs


def get_user_notifications(user, unread_only: bool = False) -> QuerySet[Notification]:
    qs = Notification.objects.filter(user=user)
    if unread_only:
        qs = qs.filter(is_read=False)
    return qs.order_by("-created_at")
