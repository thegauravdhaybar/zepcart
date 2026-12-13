from decimal import Decimal
from rest_framework import serializers

from common.storage.s3 import s3_service
from orders.models import (
    Order,
    OrderAddress,
    OrderItem,
    OrderStatusHistory,
    ReturnRequest,
    Shipment,
    ShipmentTracking,
    ShippingMethod,
)


# ==============================================================================
# SHIPPING METHOD SERIALIZERS (#A Write / #C Read)
# ==============================================================================
class ShippingMethodCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    carrier_name = serializers.CharField(max_length=120, default="ZepExpress")
    flat_rate = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.00"))
    free_shipping_above = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
        default=None,
    )
    estimated_days_min = serializers.IntegerField(min_value=1, default=3)
    estimated_days_max = serializers.IntegerField(min_value=1, default=5)
    is_active = serializers.BooleanField(default=True)


class ShippingMethodUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, required=False)
    carrier_name = serializers.CharField(max_length=120, required=False)
    flat_rate = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.00"), required=False)
    free_shipping_above = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        allow_null=True,
    )
    estimated_days_min = serializers.IntegerField(min_value=1, required=False)
    estimated_days_max = serializers.IntegerField(min_value=1, required=False)
    is_active = serializers.BooleanField(required=False)


class ShippingMethodOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.SlugField(read_only=True)
    carrier_name = serializers.CharField(read_only=True)
    flat_rate = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    free_shipping_above = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True, allow_null=True)
    estimated_days_min = serializers.IntegerField(read_only=True)
    estimated_days_max = serializers.IntegerField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


# ==============================================================================
# ORDER OUTPUT SERIALIZERS
# ==============================================================================
class OrderAddressOutputSerializer(serializers.Serializer):
    recipient_name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    line1 = serializers.CharField(read_only=True)
    line2 = serializers.CharField(read_only=True)
    city = serializers.CharField(read_only=True)
    state = serializers.CharField(read_only=True)
    postal_code = serializers.CharField(read_only=True)
    country = serializers.CharField(read_only=True)


class OrderItemOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True)
    store_name = serializers.CharField(source="seller.store_name", read_only=True)
    product_id = serializers.IntegerField(source="product.id", read_only=True)
    variant_id = serializers.IntegerField(source="variant.id", read_only=True, allow_null=True)
    product_title = serializers.CharField(read_only=True)
    variant_name = serializers.CharField(read_only=True)
    sku = serializers.CharField(read_only=True)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    tax_percent = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    quantity = serializers.IntegerField(read_only=True)
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    commission_percent = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    commission_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    seller_net_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    item_status = serializers.CharField(read_only=True)


class OrderStatusHistoryOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    note = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


class ShipmentTrackingOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    location = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    event_time = serializers.DateTimeField(read_only=True)


class ShipmentOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True)
    store_name = serializers.CharField(source="seller.store_name", read_only=True)
    carrier_name = serializers.CharField(read_only=True)
    tracking_number = serializers.CharField(read_only=True)
    tracking_url = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    shipped_at = serializers.DateTimeField(read_only=True, allow_null=True)
    delivered_at = serializers.DateTimeField(read_only=True, allow_null=True)
    tracking_events = ShipmentTrackingOutputSerializer(many=True, read_only=True)


class ReturnRequestOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    order_id = serializers.IntegerField(source="order.id", read_only=True)
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    order_item_id = serializers.IntegerField(source="order_item.id", read_only=True)
    product_title = serializers.CharField(source="order_item.product_title", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True)
    quantity = serializers.IntegerField(read_only=True)
    reason = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    evidence_url = serializers.SerializerMethodField()
    status = serializers.CharField(read_only=True)
    resolution_note = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)

    def get_evidence_url(self, obj: ReturnRequest) -> str | None:
        return s3_service.get_public_url(obj.evidence_s3_key)


class OrderOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    order_number = serializers.CharField(read_only=True)
    customer_id = serializers.IntegerField(source="customer.id", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    status = serializers.CharField(read_only=True)
    payment_method = serializers.CharField(read_only=True)
    payment_status = serializers.CharField(read_only=True)
    subtotal_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    shipping_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    coupon_code = serializers.CharField(read_only=True)
    customer_note = serializers.CharField(read_only=True)
    cancelled_reason = serializers.CharField(read_only=True)
    shipping_address = OrderAddressOutputSerializer(read_only=True)
    items = OrderItemOutputSerializer(many=True, read_only=True)
    status_history = OrderStatusHistoryOutputSerializer(many=True, read_only=True)
    shipments = ShipmentOutputSerializer(many=True, read_only=True)
    return_requests = ReturnRequestOutputSerializer(many=True, read_only=True)
    created_at = serializers.DateTimeField(read_only=True)


# ==============================================================================
# #C CUSTOMER CHECKOUT, CANCEL & RETURN INPUT SERIALIZERS
# ==============================================================================
class CheckoutInputSerializer(serializers.Serializer):
    address_id = serializers.IntegerField()
    shipping_method_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    payment_method = serializers.ChoiceField(
        choices=Order.PaymentMethod.choices,
        default=Order.PaymentMethod.COD,
    )
    coupon_code = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    customer_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class CustomerOrderFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class CustomerOrderCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class CustomerReturnCreateSerializer(serializers.Serializer):
    order_item_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, default=1)
    reason = serializers.CharField(max_length=250)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    evidence_image = serializers.ImageField(required=False, allow_null=True)


# ==============================================================================
# #S SELLER ORDER & SHIPMENT SERIALIZERS
# ==============================================================================
class SellerOrderFilterSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(choices=Order.Status.choices, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class SellerOrderItemStatusSerializer(serializers.Serializer):
    item_status = serializers.ChoiceField(
        choices=[OrderItem.ItemStatus.CONFIRMED, OrderItem.ItemStatus.PACKED]
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ShipmentCreateSerializer(serializers.Serializer):
    carrier_name = serializers.CharField(max_length=120)
    tracking_number = serializers.CharField(max_length=100)
    tracking_url = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ShipmentTrackingAddSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Shipment.ShipmentStatus.choices)
    location = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=300)


# ==============================================================================
# #A ADMIN & #SA SUPERADMIN ORDER SERIALIZERS
# ==============================================================================
class AdminOrderFilterSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(choices=Order.Status.choices, required=False, allow_null=True)
    payment_status = serializers.ChoiceField(choices=Order.PaymentStatus.choices, required=False, allow_null=True)
    seller_id = serializers.IntegerField(required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class ReturnFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ReturnRequest.ReturnStatus.choices, required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class AdminReturnResolveSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            ReturnRequest.ReturnStatus.APPROVED,
            ReturnRequest.ReturnStatus.REJECTED,
            ReturnRequest.ReturnStatus.REFUNDED,
        ]
    )
    resolution_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    restock_inventory = serializers.BooleanField(default=True)


class SuperAdminForceOrderStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
    payment_status = serializers.ChoiceField(choices=Order.PaymentStatus.choices, required=False)
    reason = serializers.CharField(max_length=500)
