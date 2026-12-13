from decimal import Decimal
from rest_framework import serializers

from common.storage.s3 import s3_service
from payments.models import (
    Invoice,
    PaymentOrder,
    PaymentTransaction,
    Refund,
    SellerSubscription,
    SubscriptionPlan,
)


# ==============================================================================
# #C CUSTOMER RAZORPAY & INVOICE SERIALIZERS
# ==============================================================================
class RazorpayOrderCreateSerializer(serializers.Serializer):
    order_id = serializers.IntegerField()


class PaymentOrderOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    order_id = serializers.IntegerField(source="order.id", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    gateway = serializers.CharField(read_only=True)
    gateway_order_id = serializers.CharField(read_only=True)
    receipt_number = serializers.CharField(read_only=True)
    currency = serializers.CharField(read_only=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    amount_paise = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


class RazorpayPaymentVerifySerializer(serializers.Serializer):
    razorpay_order_id = serializers.CharField(max_length=120)
    razorpay_payment_id = serializers.CharField(max_length=120)
    razorpay_signature = serializers.CharField(max_length=255)
    method = serializers.CharField(max_length=40, required=False, default="upi")


class PaymentTransactionOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    order_id = serializers.IntegerField(source="order.id", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    gateway_payment_id = serializers.CharField(read_only=True)
    method = serializers.CharField(read_only=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.CharField(read_only=True)
    is_signature_verified = serializers.BooleanField(read_only=True)
    captured_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


class InvoiceOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    order_id = serializers.IntegerField(source="order.id", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    invoice_number = serializers.CharField(read_only=True)
    s3_key = serializers.CharField(read_only=True)
    download_url = serializers.SerializerMethodField()
    subtotal_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    shipping_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    grand_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    issued_at = serializers.DateTimeField(read_only=True)

    def get_download_url(self, obj: Invoice) -> str:
        return s3_service.generate_presigned_download_url(obj.s3_key, expires_in=900)


# ==============================================================================
# #A ADMIN TRANSACTION & REFUND SERIALIZERS
# ==============================================================================
class AdminTransactionFilterSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(choices=PaymentTransaction.Status.choices, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class AdminRefundCreateSerializer(serializers.Serializer):
    order_id = serializers.IntegerField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    reason = serializers.CharField(max_length=500)


class AdminRefundFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Refund.Status.choices, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class RefundOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    order_id = serializers.IntegerField(source="order.id", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    gateway_refund_id = serializers.CharField(read_only=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    reason = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    processed_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


# ==============================================================================
# #SA SUPERADMIN & #S SELLER SUBSCRIPTION SERIALIZERS
# ==============================================================================
class SubscriptionPlanCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.00"))
    duration_days = serializers.IntegerField(min_value=1, default=30)
    max_active_products = serializers.IntegerField(min_value=1, default=50)
    commission_discount_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("50.00"),
        default=Decimal("0.00"),
    )
    featured_listing_quota = serializers.IntegerField(min_value=0, default=0)
    is_active = serializers.BooleanField(default=True)


class SubscriptionPlanOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.SlugField(read_only=True)
    description = serializers.CharField(read_only=True)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    duration_days = serializers.IntegerField(read_only=True)
    max_active_products = serializers.IntegerField(read_only=True)
    commission_discount_percent = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    featured_listing_quota = serializers.IntegerField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class SellerSubscribeInputSerializer(serializers.Serializer):
    plan_id = serializers.IntegerField()
    payment_reference = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    auto_renew = serializers.BooleanField(default=False)


class SellerSubscriptionOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True)
    plan = SubscriptionPlanOutputSerializer(read_only=True)
    status = serializers.CharField(read_only=True)
    amount_paid = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    payment_reference = serializers.CharField(read_only=True)
    starts_at = serializers.DateTimeField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)
    auto_renew = serializers.BooleanField(read_only=True)
