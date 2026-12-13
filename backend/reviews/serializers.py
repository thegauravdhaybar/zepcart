from rest_framework import serializers

from common.storage.s3 import s3_service
from reviews.models import DeviceToken, Notification, ProductReview, ReviewImage


class ReviewImageOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    s3_key = serializers.CharField(read_only=True)
    image_url = serializers.SerializerMethodField()

    def get_image_url(self, obj: ReviewImage) -> str | None:
        return s3_service.get_public_url(obj.s3_key)


class ProductReviewCreateSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(max_length=180, required=False, allow_blank=True, default="")
    comment = serializers.CharField(required=False, allow_blank=True, default="")
    images = serializers.ListField(
        child=serializers.ImageField(),
        required=False,
        allow_empty=True,
        max_length=5,
    )


class ProductReviewFilterListSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    rating = serializers.IntegerField(min_value=1, max_value=5, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class ProductReviewOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    customer_id = serializers.IntegerField(source="customer.id", read_only=True)
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    rating = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)
    comment = serializers.CharField(read_only=True)
    is_verified_purchase = serializers.BooleanField(read_only=True)
    moderation_status = serializers.CharField(read_only=True)
    moderation_note = serializers.CharField(read_only=True)
    helpful_count = serializers.IntegerField(read_only=True)
    images = ReviewImageOutputSerializer(many=True, read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


class AdminReviewFilterSerializer(serializers.Serializer):
    moderation_status = serializers.ChoiceField(
        choices=ProductReview.ModerationStatus.choices,
        required=False,
        allow_null=True,
    )
    product_id = serializers.IntegerField(required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class AdminReviewModerateSerializer(serializers.Serializer):
    moderation_status = serializers.ChoiceField(
        choices=[ProductReview.ModerationStatus.APPROVED, ProductReview.ModerationStatus.REJECTED]
    )
    moderation_note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class NotificationOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    category = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True)
    action_url = serializers.CharField(read_only=True)
    is_read = serializers.BooleanField(read_only=True)
    read_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


class DeviceTokenRegisterSerializer(serializers.Serializer):
    platform = serializers.ChoiceField(choices=DeviceToken.Platform.choices, default=DeviceToken.Platform.WEB)
    token = serializers.CharField(max_length=512)


class AdminBroadcastNotificationSerializer(serializers.Serializer):
    user_id = serializers.IntegerField()
    category = serializers.ChoiceField(choices=Notification.Category.choices, default=Notification.Category.SYSTEM)
    title = serializers.CharField(max_length=200)
    message = serializers.CharField()
    action_url = serializers.CharField(max_length=400, required=False, allow_blank=True, default="")
