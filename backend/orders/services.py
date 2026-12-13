import uuid
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from accounts.models import Address, SellerProfile, User
from adminpanel.models import PlatformCommission, PlatformSettings
from cart.selectors import get_cart_items_queryset, get_or_create_user_cart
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
from products.models import Product, ProductVariant, StockMovement
from products.services import _sync_low_stock_alert


def _resolve_commission_percent(product: Product) -> Decimal:
    seller_rule = PlatformCommission.objects.filter(
        scope=PlatformCommission.Scope.SELLER,
        seller=product.seller,
        is_active=True,
    ).first()
    if seller_rule:
        return seller_rule.commission_percent

    cat_rule = PlatformCommission.objects.filter(
        scope=PlatformCommission.Scope.CATEGORY,
        product_type_id=product.product_type_id,
        is_active=True,
    ).first()
    if cat_rule:
        return cat_rule.commission_percent

    global_rule = PlatformCommission.objects.filter(
        scope=PlatformCommission.Scope.GLOBAL,
        is_active=True,
    ).first()
    if global_rule:
        return global_rule.commission_percent

    return PlatformSettings.get_solo().default_commission_percent


def _generate_order_number() -> str:
    date_part = datetime.now(dt_timezone.utc).strftime("%Y%m%d")
    return f"ZPC-{date_part}-{uuid.uuid4().hex[:6].upper()}"


@transaction.atomic
def create_shipping_method(*, validated_data: dict) -> ShippingMethod:
    name = validated_data["name"].strip()
    if ShippingMethod.objects.filter(name__iexact=name).exists():
        raise ValidationError({"name": "A shipping method with this name already exists."})
    base_code = slugify(name)[:50] or "ship"
    code = f"{base_code}-{uuid.uuid4().hex[:4]}"
    return ShippingMethod.objects.create(
        name=name,
        code=code,
        carrier_name=validated_data.get("carrier_name", "ZepExpress").strip(),
        flat_rate=validated_data["flat_rate"],
        free_shipping_above=validated_data.get("free_shipping_above"),
        estimated_days_min=validated_data.get("estimated_days_min", 3),
        estimated_days_max=validated_data.get("estimated_days_max", 5),
        is_active=validated_data.get("is_active", True),
    )


@transaction.atomic
def checkout_customer_cart(*, customer: User, validated_data: dict) -> Order:
    address = Address.objects.filter(id=validated_data["address_id"], user=customer).first()
    if not address:
        raise ValidationError({"address_id": "Invalid shipping address."})

    shipping_method = None
    if validated_data.get("shipping_method_id"):
        shipping_method = ShippingMethod.objects.filter(
            id=validated_data["shipping_method_id"],
            is_active=True,
        ).first()
        if not shipping_method:
            raise ValidationError({"shipping_method_id": "Invalid or inactive shipping method."})

    cart = get_or_create_user_cart(customer)
    cart_items = list(get_cart_items_queryset(cart))
    if not cart_items:
        raise ValidationError({"cart": "Cannot checkout an empty cart."})

    subtotal = Decimal("0.00")
    total_tax = Decimal("0.00")
    prepared_lines = []

    for c_item in cart_items:
        product = Product.objects.select_for_update().select_related("seller").filter(id=c_item.product_id).first()
        if (
            not product
            or not product.is_active
            or product.moderation_status != Product.ModerationStatus.APPROVED
            or product.seller.verification_status != SellerProfile.VerificationStatus.APPROVED
        ):
            raise ValidationError({"cart": f"Product '{c_item.product.title}' is no longer available."})

        variant = None
        if c_item.variant_id:
            variant = ProductVariant.objects.select_for_update().filter(
                id=c_item.variant_id,
                product=product,
                is_active=True,
            ).first()
            if not variant:
                raise ValidationError({"cart": f"Selected variant for '{product.title}' is unavailable."})
            if variant.stock_quantity < c_item.quantity:
                raise ValidationError(
                    {"cart": f"Insufficient stock for '{product.title} - {variant.variant_name}'. Available: {variant.stock_quantity}."}
                )
            unit_price = variant.price
            sku = variant.sku
            variant_name = variant.variant_name
        else:
            if product.stock_quantity < c_item.quantity:
                raise ValidationError(
                    {"cart": f"Insufficient stock for '{product.title}'. Available: {product.stock_quantity}."}
                )
            unit_price = product.base_price
            sku = product.sku
            variant_name = ""

        line_sub = unit_price * c_item.quantity
        line_tax = (line_sub * product.tax_percent / Decimal("100.00")).quantize(Decimal("0.01"))
        line_total = line_sub + line_tax

        comm_pct = _resolve_commission_percent(product)
        comm_amt = (line_sub * comm_pct / Decimal("100.00")).quantize(Decimal("0.01"))
        seller_net = line_sub - comm_amt

        subtotal += line_sub
        total_tax += line_tax

        prepared_lines.append(
            {
                "product": product,
                "variant": variant,
                "quantity": c_item.quantity,
                "unit_price": unit_price,
                "sku": sku,
                "variant_name": variant_name,
                "tax_percent": product.tax_percent,
                "tax_amount": line_tax,
                "line_total": line_total,
                "commission_percent": comm_pct,
                "commission_amount": comm_amt,
                "seller_net_amount": seller_net,
            }
        )

    shipping_amount = Decimal("0.00")
    if shipping_method:
        if shipping_method.free_shipping_above is not None and subtotal >= shipping_method.free_shipping_above:
            shipping_amount = Decimal("0.00")
        else:
            shipping_amount = shipping_method.flat_rate

    discount_amount = Decimal("0.00")
    coupon_code = (validated_data.get("coupon_code") or "").strip().upper()
    # Coupon redemption engine hooks in Batch 4; preserve code if passed
    total_amount = max(Decimal("0.00"), subtotal + total_tax + shipping_amount - discount_amount)

    payment_method = validated_data.get("payment_method", Order.PaymentMethod.COD)
    initial_order_status = (
        Order.Status.CONFIRMED if payment_method == Order.PaymentMethod.COD else Order.Status.PENDING
    )

    order = Order.objects.create(
        order_number=_generate_order_number(),
        customer=customer,
        shipping_method=shipping_method,
        status=initial_order_status,
        payment_method=payment_method,
        payment_status=Order.PaymentStatus.UNPAID,
        subtotal_amount=subtotal,
        tax_amount=total_tax,
        shipping_amount=shipping_amount,
        discount_amount=discount_amount,
        total_amount=total_amount,
        coupon_code=coupon_code,
        customer_note=validated_data.get("customer_note", ""),
    )

    OrderAddress.objects.create(
        order=order,
        recipient_name=address.recipient_name,
        phone=address.phone,
        line1=address.line1,
        line2=address.line2,
        city=address.city,
        state=address.state,
        postal_code=address.postal_code,
        country=address.country,
    )

    for line in prepared_lines:
        product = line["product"]
        variant = line["variant"]
        qty = line["quantity"]

        OrderItem.objects.create(
            order=order,
            seller=product.seller,
            product=product,
            variant=variant,
            product_title=product.title,
            variant_name=line["variant_name"],
            sku=line["sku"],
            unit_price=line["unit_price"],
            tax_percent=line["tax_percent"],
            tax_amount=line["tax_amount"],
            quantity=qty,
            line_total=line["line_total"],
            commission_percent=line["commission_percent"],
            commission_amount=line["commission_amount"],
            seller_net_amount=line["seller_net_amount"],
            item_status=(
                OrderItem.ItemStatus.CONFIRMED
                if initial_order_status == Order.Status.CONFIRMED
                else OrderItem.ItemStatus.PENDING
            ),
        )

        # Deduct stock & log StockMovement
        if variant:
            variant.stock_quantity -= qty
            variant.save(update_fields=["stock_quantity", "updated_at"])
            total_var_stock = product.variants.filter(is_active=True).aggregate(total=Sum("stock_quantity"))["total"] or 0
            product.stock_quantity = total_var_stock
            product.save(update_fields=["stock_quantity", "updated_at"])
            bal_after = variant.stock_quantity
        else:
            product.stock_quantity -= qty
            product.save(update_fields=["stock_quantity", "updated_at"])
            bal_after = product.stock_quantity

        StockMovement.objects.create(
            product=product,
            variant=variant,
            delta=-qty,
            balance_after=bal_after,
            reason=StockMovement.Reason.ORDER_RESERVED,
            reference_id=order.order_number,
            note=f"Reserved for order {order.order_number}",
            created_by=customer,
        )
        _sync_low_stock_alert(product=product, variant=variant)

    OrderStatusHistory.objects.create(
        order=order,
        status=order.status,
        note=f"Order placed via {payment_method}.",
        changed_by=customer,
    )

    # Clear cart after successful order creation
    cart.items.all().delete()
    return order


@transaction.atomic
def cancel_customer_order(*, order: Order, reason: str, actor: User) -> Order:
    if order.status not in {Order.Status.PENDING, Order.Status.CONFIRMED, Order.Status.PROCESSING}:
        raise ValidationError({"status": f"Orders in '{order.status}' status cannot be cancelled."})

    for item in order.items.select_related("product", "variant").all():
        if item.item_status == OrderItem.ItemStatus.CANCELLED:
            continue
        product = Product.objects.select_for_update().get(id=item.product_id)
        variant = ProductVariant.objects.select_for_update().get(id=item.variant_id) if item.variant_id else None

        if variant:
            variant.stock_quantity += item.quantity
            variant.save(update_fields=["stock_quantity", "updated_at"])
            total_var = product.variants.filter(is_active=True).aggregate(total=Sum("stock_quantity"))["total"] or 0
            product.stock_quantity = total_var
            product.save(update_fields=["stock_quantity", "updated_at"])
            bal_after = variant.stock_quantity
        else:
            product.stock_quantity += item.quantity
            product.save(update_fields=["stock_quantity", "updated_at"])
            bal_after = product.stock_quantity

        StockMovement.objects.create(
            product=product,
            variant=variant,
            delta=item.quantity,
            balance_after=bal_after,
            reason=StockMovement.Reason.ORDER_RELEASED,
            reference_id=order.order_number,
            note=f"Restocked due to order cancellation: {reason[:120]}",
            created_by=actor,
        )
        _sync_low_stock_alert(product=product, variant=variant)

        item.item_status = OrderItem.ItemStatus.CANCELLED
        item.save(update_fields=["item_status"])

    order.status = Order.Status.CANCELLED
    order.cancelled_reason = reason.strip()
    order.cancelled_at = timezone.now()
    if order.payment_status == Order.PaymentStatus.PAID:
        order.payment_status = Order.PaymentStatus.REFUNDED
    order.save(update_fields=["status", "cancelled_reason", "cancelled_at", "payment_status", "updated_at"])

    OrderStatusHistory.objects.create(
        order=order,
        status=Order.Status.CANCELLED,
        note=f"Cancelled by customer: {reason.strip()}",
        changed_by=actor,
    )
    return order


@transaction.atomic
def create_seller_shipment(*, order: Order, seller: SellerProfile, validated_data: dict, actor: User) -> Shipment:
    if order.status in {Order.Status.CANCELLED, Order.Status.DELIVERED, Order.Status.RETURNED}:
        raise ValidationError({"order": f"Cannot create shipment for order in '{order.status}' status."})

    seller_items = order.items.filter(seller=seller).exclude(item_status=OrderItem.ItemStatus.CANCELLED)
    if not seller_items.exists():
        raise ValidationError({"order": "No active order items found for this seller."})

    tracking_number = validated_data["tracking_number"].strip().upper()
    if Shipment.objects.filter(tracking_number=tracking_number).exists():
        raise ValidationError({"tracking_number": "Tracking number already exists."})

    now = timezone.now()
    shipment = Shipment.objects.create(
        order=order,
        seller=seller,
        shipping_method=order.shipping_method,
        carrier_name=validated_data["carrier_name"].strip(),
        tracking_number=tracking_number,
        tracking_url=validated_data.get("tracking_url", ""),
        status=Shipment.ShipmentStatus.PICKED_UP,
        shipped_at=now,
    )

    ShipmentTracking.objects.create(
        shipment=shipment,
        status=Shipment.ShipmentStatus.PICKED_UP,
        location="Seller Warehouse",
        description=f"Shipment handed over to {shipment.carrier_name} (AWB: {tracking_number}).",
    )

    seller_items.update(item_status=OrderItem.ItemStatus.SHIPPED)
    if order.status in {Order.Status.PENDING, Order.Status.CONFIRMED, Order.Status.PROCESSING}:
        order.status = Order.Status.SHIPPED
        order.save(update_fields=["status", "updated_at"])
        OrderStatusHistory.objects.create(
            order=order,
            status=Order.Status.SHIPPED,
            note=f"Shipped via {shipment.carrier_name} ({tracking_number}).",
            changed_by=actor,
        )

    return shipment


@transaction.atomic
def add_shipment_tracking_event(
    *,
    shipment: Shipment,
    validated_data: dict,
    actor: User,
) -> ShipmentTracking:
    new_status = validated_data["status"]
    event = ShipmentTracking.objects.create(
        shipment=shipment,
        status=new_status,
        location=validated_data.get("location", ""),
        description=validated_data["description"].strip(),
    )

    shipment.status = new_status
    update_fields = ["status", "updated_at"]
    if new_status == Shipment.ShipmentStatus.DELIVERED:
        now = timezone.now()
        shipment.delivered_at = now
        update_fields.append("delivered_at")

        order = shipment.order
        order.items.filter(seller=shipment.seller).exclude(item_status=OrderItem.ItemStatus.CANCELLED).update(
            item_status=OrderItem.ItemStatus.DELIVERED
        )
        # If all active items across the order are delivered, mark order DELIVERED
        undelivered = order.items.exclude(
            item_status__in=[OrderItem.ItemStatus.DELIVERED, OrderItem.ItemStatus.CANCELLED]
        ).exists()
        if not undelivered:
            order.status = Order.Status.DELIVERED
            order.delivered_at = now
            if order.payment_method == Order.PaymentMethod.COD:
                order.payment_status = Order.PaymentStatus.PAID
            order.save(update_fields=["status", "delivered_at", "payment_status", "updated_at"])
            OrderStatusHistory.objects.create(
                order=order,
                status=Order.Status.DELIVERED,
                note="All packages delivered to customer.",
                changed_by=actor,
            )

    shipment.save(update_fields=update_fields)
    return event


@transaction.atomic
def create_customer_return_request(*, order: Order, customer: User, validated_data: dict) -> ReturnRequest:
    if order.status != Order.Status.DELIVERED:
        raise ValidationError({"order": "Returns can only be requested after order delivery."})

    order_item = order.items.filter(id=validated_data["order_item_id"]).first()
    if not order_item:
        raise ValidationError({"order_item_id": "Order item does not belong to this order."})

    if validated_data["quantity"] > order_item.quantity:
        raise ValidationError({"quantity": f"Cannot return more than purchased quantity ({order_item.quantity})."})

    if ReturnRequest.objects.filter(
        order_item=order_item,
        status__in=[ReturnRequest.ReturnStatus.REQUESTED, ReturnRequest.ReturnStatus.APPROVED],
    ).exists():
        raise ValidationError({"order_item_id": "An active return request already exists for this item."})

    evidence_file = validated_data.get("evidence_image")
    s3_key = ""
    if evidence_file:
        s3_key = s3_service.upload_fileobj(
            file_obj=evidence_file,
            folder="order-returns",
            entity_id=order.id,
            is_public=True,
        )

    ret_req = ReturnRequest.objects.create(
        order=order,
        order_item=order_item,
        customer=customer,
        seller=order_item.seller,
        quantity=validated_data["quantity"],
        reason=validated_data["reason"].strip(),
        description=validated_data.get("description", ""),
        evidence_s3_key=s3_key,
    )

    order_item.item_status = OrderItem.ItemStatus.RETURN_REQUESTED
    order_item.save(update_fields=["item_status"])
    order.status = Order.Status.RETURN_REQUESTED
    order.save(update_fields=["status", "updated_at"])
    OrderStatusHistory.objects.create(
        order=order,
        status=Order.Status.RETURN_REQUESTED,
        note=f"Return requested for {order_item.product_title}: {ret_req.reason}",
        changed_by=customer,
    )
    return ret_req


@transaction.atomic
def resolve_return_request(
    *,
    return_req: ReturnRequest,
    decision: str,
    resolution_note: str,
    restock_inventory: bool,
    admin_user: User,
) -> ReturnRequest:
    if return_req.status not in {ReturnRequest.ReturnStatus.REQUESTED, ReturnRequest.ReturnStatus.APPROVED}:
        raise ValidationError({"status": f"Return request is already '{return_req.status}'."})

    return_req.status = decision
    return_req.resolution_note = resolution_note.strip()
    return_req.resolved_by = admin_user
    return_req.save(update_fields=["status", "resolution_note", "resolved_by", "updated_at"])

    item = return_req.order_item
    order = return_req.order

    if decision in {ReturnRequest.ReturnStatus.APPROVED, ReturnRequest.ReturnStatus.REFUNDED}:
        item.item_status = OrderItem.ItemStatus.RETURNED
        item.save(update_fields=["item_status"])

        if restock_inventory:
            product = Product.objects.select_for_update().get(id=item.product_id)
            variant = ProductVariant.objects.select_for_update().get(id=item.variant_id) if item.variant_id else None
            if variant:
                variant.stock_quantity += return_req.quantity
                variant.save(update_fields=["stock_quantity", "updated_at"])
                total_var = product.variants.filter(is_active=True).aggregate(total=Sum("stock_quantity"))["total"] or 0
                product.stock_quantity = total_var
                product.save(update_fields=["stock_quantity", "updated_at"])
                bal_after = variant.stock_quantity
            else:
                product.stock_quantity += return_req.quantity
                product.save(update_fields=["stock_quantity", "updated_at"])
                bal_after = product.stock_quantity

            StockMovement.objects.create(
                product=product,
                variant=variant,
                delta=return_req.quantity,
                balance_after=bal_after,
                reason=StockMovement.Reason.RETURN_RESTOCK,
                reference_id=order.order_number,
                note=f"Restocked from approved return #{return_req.id}",
                created_by=admin_user,
            )
            _sync_low_stock_alert(product=product, variant=variant)

        order.status = Order.Status.RETURNED
        if decision == ReturnRequest.ReturnStatus.REFUNDED or order.payment_status == Order.PaymentStatus.PAID:
            order.payment_status = Order.PaymentStatus.REFUNDED
        order.save(update_fields=["status", "payment_status", "updated_at"])
        OrderStatusHistory.objects.create(
            order=order,
            status=Order.Status.RETURNED,
            note=f"Return #{return_req.id} {decision}. {resolution_note}".strip(),
            changed_by=admin_user,
        )
    elif decision == ReturnRequest.ReturnStatus.REJECTED:
        item.item_status = OrderItem.ItemStatus.DELIVERED
        item.save(update_fields=["item_status"])
        order.status = Order.Status.DELIVERED
        order.save(update_fields=["status", "updated_at"])

    return return_req
