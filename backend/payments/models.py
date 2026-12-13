from decimal import Decimal
from django.conf import settings
from django.db import models


class PaymentOrder(models.Model):
    class Status(models.TextChoices):
        CREATED = "CREATED", "Created"
        ATTEMPTED = "ATTEMPTED", "Attempted"
        PAID = "PAID", "Paid"
        FAILED = "FAILED", "Failed"
        EXPIRED = "EXPIRED", "Expired"

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="payment_orders",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payment_orders",
    )
    gateway = models.CharField(max_length=30, default="RAZORPAY")
    gateway_order_id = models.CharField(max_length=120, unique=True, db_index=True)
    receipt_number = models.CharField(max_length=64, unique=True)
    currency = models.CharField(max_length=10, default="INR")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paise = models.PositiveBigIntegerField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.CREATED,
        db_index=True,
    )
    gateway_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payments_payment_order"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.gateway_order_id} ({self.status})"


class PaymentTransaction(models.Model):
    class Status(models.TextChoices):
        AUTHORIZED = "AUTHORIZED", "Authorized"
        CAPTURED = "CAPTURED", "Captured"
        FAILED = "FAILED", "Failed"
        REFUNDED = "REFUNDED", "Refunded"

    payment_order = models.ForeignKey(
        PaymentOrder,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="payment_transactions",
    )
    gateway_payment_id = models.CharField(max_length=120, unique=True, db_index=True)
    gateway_signature = models.CharField(max_length=255, blank=True, default="")
    method = models.CharField(max_length=40, blank=True, default="upi")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.CAPTURED,
        db_index=True,
    )
    is_signature_verified = models.BooleanField(default=False)
    raw_payload = models.JSONField(default=dict, blank=True)
    captured_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payments_transaction"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.gateway_payment_id} ({self.status})"


class PaymentWebhookEvent(models.Model):
    event_id = models.CharField(max_length=150, unique=True, db_index=True)
    event_type = models.CharField(max_length=100, db_index=True)
    gateway_order_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    gateway_payment_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    signature_valid = models.BooleanField(default=False)
    processed = models.BooleanField(default=False, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payments_webhook_event"
        ordering = ["-received_at"]


class Refund(models.Model):
    class Status(models.TextChoices):
        INITIATED = "INITIATED", "Initiated"
        PROCESSED = "PROCESSED", "Processed"
        FAILED = "FAILED", "Failed"

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="refunds",
    )
    transaction = models.ForeignKey(
        PaymentTransaction,
        on_delete=models.PROTECT,
        related_name="refunds",
    )
    gateway_refund_id = models.CharField(max_length=120, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=500)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROCESSED,
        db_index=True,
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payments_refund"
        ordering = ["-created_at"]


class Invoice(models.Model):
    order = models.OneToOneField(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="invoice",
    )
    invoice_number = models.CharField(max_length=40, unique=True, db_index=True)
    s3_key = models.CharField(max_length=512)
    subtotal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_amount = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payments_invoice"
        ordering = ["-issued_at"]


# ==============================================================================
# SELLER SUBSCRIPTION PLANS & ENTITLEMENTS
# ==============================================================================
class SubscriptionPlan(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.SlugField(max_length=60, unique=True)
    description = models.CharField(max_length=500, blank=True, default="")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.PositiveIntegerField(default=30)
    max_active_products = models.PositiveIntegerField(default=50)
    commission_discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    featured_listing_quota = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payments_subscription_plan"
        ordering = ["price", "id"]

    def __str__(self) -> str:
        return f"{self.name} (INR {self.price})"


class SellerSubscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    seller = models.ForeignKey(
        "accounts.SellerProfile",
        on_delete=models.CASCADE,
        related_name="subscriptions",
    )
    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="seller_subscriptions",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2)
    payment_reference = models.CharField(max_length=120, blank=True, default="")
    starts_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    auto_renew = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payments_seller_subscription"
        ordering = ["-created_at"]
