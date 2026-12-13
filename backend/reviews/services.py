from decimal import Decimal
from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from common.storage.s3 import s3_service
from orders.models import OrderItem
from products.models import Product
from reviews.models import DeviceToken, Notification, ProductReview, ReviewImage


def recalculate_product_rating(product: Product) -> None:
    agg = ProductReview.objects.filter(
        product=product,
        moderation_status=ProductReview.ModerationStatus.APPROVED,
    ).aggregate(avg=Avg("rating"), cnt=Count("id"))

    avg_val = Decimal(str(agg["avg"] or "0.00")).quantize(Decimal("0.01"))
    product.average_rating = avg_val
    product.review_count = agg["cnt"] or 0
    product.save(update_fields=["average_rating", "review_count", "updated_at"])


@transaction.atomic
def create_verified_product_review(*, customer: User, validated_data: dict) -> ProductReview:
    product = Product.objects.filter(id=validated_data["product_id"], is_active=True).first()
    if not product:
        raise ValidationError({"product_id": "Product not found."})

    if ProductReview.objects.filter(product=product, customer=customer).exists():
        raise ValidationError({"product_id": "You have already reviewed this product."})

    delivered_item = (
        OrderItem.objects.filter(
            order__customer=customer,
            product=product,
            item_status=OrderItem.ItemStatus.DELIVERED,
        )
        .order_by("-created_at")
        .first()
    )
    if not delivered_item:
        raise ValidationError(
            {"product_id": "Only customers with a delivered purchase of this product can submit a review."}
        )

    image_files = validated_data.pop("images", [])
    uploaded_keys: list[str] = []

    try:
        review = ProductReview.objects.create(
            product=product,
            customer=customer,
            order_item=delivered_item,
            rating=validated_data["rating"],
            title=validated_data.get("title", "").strip(),
            comment=validated_data.get("comment", "").strip(),
            is_verified_purchase=True,
            moderation_status=ProductReview.ModerationStatus.APPROVED,
        )

        img_rows = []
        for f_obj in image_files:
            s3_key = s3_service.upload_fileobj(
                file_obj=f_obj,
                folder="reviews",
                entity_id=review.id,
                is_public=True,
            )
            uploaded_keys.append(s3_key)
            img_rows.append(ReviewImage(review=review, s3_key=s3_key))
        if img_rows:
            ReviewImage.objects.bulk_create(img_rows)

        recalculate_product_rating(product)
        return review
    except Exception:
        if uploaded_keys:
            s3_service.delete_objects(uploaded_keys)
        raise


@transaction.atomic
def moderate_product_review(
    *,
    review: ProductReview,
    moderation_status: str,
    moderation_note: str,
) -> ProductReview:
    review.moderation_status = moderation_status
    review.moderation_note = moderation_note.strip()
    review.save(update_fields=["moderation_status", "moderation_note", "updated_at"])
    recalculate_product_rating(review.product)
    return review


def send_in_app_notification(
    *,
    user: User,
    category: str,
    title: str,
    message: str,
    action_url: str = "",
) -> Notification:
    return Notification.objects.create(
        user=user,
        category=category,
        title=title[:200],
        message=message,
        action_url=action_url,
    )


def register_user_device_token(*, user: User, platform: str, token: str) -> DeviceToken:
    obj, _ = DeviceToken.objects.update_or_create(
        token=token.strip(),
        defaults={"user": user, "platform": platform, "is_active": True},
    )
    return obj
