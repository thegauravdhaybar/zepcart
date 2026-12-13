from django.conf import settings
from django.db import models


class ProductReview(models.Model):
    class ModerationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Moderation"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="product_reviews",
    )
    order_item = models.ForeignKey(
        "orders.OrderItem",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
    )
    rating = models.PositiveSmallIntegerField()  # 1 to 5
    title = models.CharField(max_length=180, blank=True, default="")
    comment = models.TextField(blank=True, default="")
    is_verified_purchase = models.BooleanField(default=True)
    moderation_status = models.CharField(
        max_length=20,
        choices=ModerationStatus.choices,
        default=ModerationStatus.APPROVED,
        db_index=True,
    )
    moderation_note = models.CharField(max_length=300, blank=True, default="")
    helpful_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reviews_product_review"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["product", "customer"], name="uq_review_product_customer"),
        ]

    def __str__(self) -> str:
        return f"{self.product.title} - {self.rating}★ by {self.customer.email}"


class ReviewImage(models.Model):
    review = models.ForeignKey(
        ProductReview,
        on_delete=models.CASCADE,
        related_name="images",
    )
    s3_key = models.CharField(max_length=512)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reviews_review_image"
        ordering = ["id"]


# ==============================================================================
# IN-APP NOTIFICATIONS, DEVICE TOKENS & EMAIL LOGS
# ==============================================================================
class Notification(models.Model):
    class Category(models.TextChoices):
        ORDER = "ORDER", "Order Update"
        PAYMENT = "PAYMENT", "Payment & Refund"
        KYC = "KYC", "Seller KYC"
        PROMOTION = "PROMOTION", "Promotion"
        SYSTEM = "SYSTEM", "System Alert"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.SYSTEM, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    action_url = models.CharField(max_length=400, blank=True, default="")
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "reviews_notification"
        ordering = ["-created_at"]


class DeviceToken(models.Model):
    class Platform(models.TextChoices):
        WEB = "WEB", "Web Browser"
        ANDROID = "ANDROID", "Android"
        IOS = "IOS", "iOS"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="device_tokens",
    )
    platform = models.CharField(max_length=15, choices=Platform.choices, default=Platform.WEB)
    token = models.CharField(max_length=512, unique=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reviews_device_token"


class EmailLog(models.Model):
    recipient = models.EmailField(db_index=True)
    subject = models.CharField(max_length=255)
    body = models.TextField()
    is_sent = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reviews_email_log"
        ordering = ["-created_at"]
