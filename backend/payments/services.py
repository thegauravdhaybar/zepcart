import hashlib
import hmac
import io
import json
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from accounts.models import SellerProfile, User
from common.storage.s3 import s3_service
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import (
    Invoice,
    PaymentOrder,
    PaymentTransaction,
    PaymentWebhookEvent,
    Refund,
    SellerSubscription,
    SubscriptionPlan,
)


def compute_razorpay_payment_signature(razorpay_order_id: str, razorpay_payment_id: str) -> str:
    secret = settings.RAZORPAY_KEY_SECRET.encode("utf-8")
    msg = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def verify_razorpay_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    if not signature_header:
        return False
    secret = settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8")
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def _generate_and_upload_invoice(order: Order) -> Invoice:
    existing = Invoice.objects.filter(order=order).first()
    if existing:
        return existing

    date_str = datetime.now(dt_timezone.utc).strftime("%Y%m%d")
    inv_num = f"INV-{date_str}-{uuid.uuid4().hex[:6].upper()}"

    # Minimal valid single-page PDF receipt uploaded privately to S3
    pdf_text = (
        f"ZEPCART TAX INVOICE\n"
        f"Invoice Number: {inv_num}\n"
        f"Order Number: {order.order_number}\n"
        f"Customer: {order.customer.email}\n"
        f"Subtotal: INR {order.subtotal_amount}\n"
        f"Tax: INR {order.tax_amount}\n"
        f"Shipping: INR {order.shipping_amount}\n"
        f"Discount: INR {order.discount_amount}\n"
        f"Grand Total: INR {order.total_amount}\n"
    )
    pdf_bytes = (
        b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>endobj\n"
        b"% " + pdf_text.encode("utf-8") + b"\ntrailer<< /Root 1 0 R >>\n%%EOF"
    )
    upload_file = SimpleUploadedFile(f"{inv_num}.pdf", pdf_bytes, content_type="application/pdf")
    s3_key = s3_service.upload_fileobj(
        file_obj=upload_file,
        folder="invoices",
        entity_id=order.id,
        allowed_mime_types=s3_service.ALLOWED_DOC_TYPES,
        is_public=False,
    )

    return Invoice.objects.create(
        order=order,
        invoice_number=inv_num,
        s3_key=s3_key,
        subtotal_amount=order.subtotal_amount,
        tax_amount=order.tax_amount,
        shipping_amount=order.shipping_amount,
        discount_amount=order.discount_amount,
        grand_total=order.total_amount,
    )


@transaction.atomic
def create_razorpay_payment_order(*, customer: User, order_id: int) -> PaymentOrder:
    order = Order.objects.filter(id=order_id, customer=customer).first()
    if not order:
        raise ValidationError({"order_id": "Order not found."})
    if order.payment_status == Order.PaymentStatus.PAID:
        raise ValidationError({"order_id": "This order is already paid."})
    if order.status == Order.Status.CANCELLED:
        raise ValidationError({"order_id": "Cannot pay for a cancelled order."})

    amount_paise = int((order.total_amount * 100).quantize(Decimal("1")))
    gateway_order_id = f"order_{uuid.uuid4().hex[:14]}"
    receipt_number = f"rcpt_{order.order_number}_{uuid.uuid4().hex[:4]}"

    return PaymentOrder.objects.create(
        order=order,
        customer=customer,
        gateway="RAZORPAY",
        gateway_order_id=gateway_order_id,
        receipt_number=receipt_number,
        currency="INR",
        amount=order.total_amount,
        amount_paise=amount_paise,
        status=PaymentOrder.Status.CREATED,
        gateway_response={
            "id": gateway_order_id,
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt_number,
            "key_id": settings.RAZORPAY_KEY_ID,
        },
    )


@transaction.atomic
def verify_and_capture_razorpay_payment(
    *,
    customer: User,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    method: str = "upi",
) -> tuple[PaymentTransaction, Invoice]:
    pay_order = (
        PaymentOrder.objects.select_for_update()
        .select_related("order", "order__customer")
        .filter(gateway_order_id=razorpay_order_id, customer=customer)
        .first()
    )
    if not pay_order:
        raise ValidationError({"razorpay_order_id": "Payment order not found."})

    expected_sig = compute_razorpay_payment_signature(razorpay_order_id, razorpay_payment_id)
    if not hmac.compare_digest(expected_sig, razorpay_signature.strip()):
        pay_order.status = PaymentOrder.Status.FAILED
        pay_order.save(update_fields=["status", "updated_at"])
        raise ValidationError({"razorpay_signature": "Invalid Razorpay payment signature."})

    existing_tx = PaymentTransaction.objects.filter(gateway_payment_id=razorpay_payment_id).first()
    if existing_tx:
        invoice = _generate_and_upload_invoice(pay_order.order)
        return existing_tx, invoice

    now = timezone.now()
    tx = PaymentTransaction.objects.create(
        payment_order=pay_order,
        order=pay_order.order,
        gateway_payment_id=razorpay_payment_id,
        gateway_signature=razorpay_signature.strip(),
        method=method,
        amount=pay_order.amount,
        status=PaymentTransaction.Status.CAPTURED,
        is_signature_verified=True,
        captured_at=now,
    )

    pay_order.status = PaymentOrder.Status.PAID
    pay_order.save(update_fields=["status", "updated_at"])

    order = pay_order.order
    order.payment_status = Order.PaymentStatus.PAID
    if order.status == Order.Status.PENDING:
        order.status = Order.Status.CONFIRMED
        order.items.filter(item_status=OrderItem.ItemStatus.PENDING).update(item_status=OrderItem.ItemStatus.CONFIRMED)
        OrderStatusHistory.objects.create(
            order=order,
            status=Order.Status.CONFIRMED,
            note=f"Online payment captured via Razorpay ({razorpay_payment_id}).",
            changed_by=customer,
        )
    order.save(update_fields=["payment_status", "status", "updated_at"])

    invoice = _generate_and_upload_invoice(order)
    return tx, invoice


@transaction.atomic
def process_razorpay_webhook(*, raw_body: bytes, signature_header: str) -> dict:
    sig_valid = verify_razorpay_webhook_signature(raw_body, signature_header)
    if not sig_valid:
        raise ValidationError({"signature": "Invalid Razorpay webhook signature."})

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError({"payload": "Malformed JSON webhook body."}) from exc

    event_id = str(payload.get("event_id") or payload.get("id") or uuid.uuid4().hex)
    event_type = str(payload.get("event") or "unknown")

    existing = PaymentWebhookEvent.objects.filter(event_id=event_id).first()
    if existing and existing.processed:
        return {"event_id": event_id, "status": "already_processed"}

    entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    gw_order_id = entity.get("order_id", "")
    gw_payment_id = entity.get("id", "")

    webhook_rec, _ = PaymentWebhookEvent.objects.get_or_create(
        event_id=event_id,
        defaults={
            "event_type": event_type,
            "gateway_order_id": gw_order_id,
            "gateway_payment_id": gw_payment_id,
            "signature_valid": True,
            "payload": payload,
        },
    )

    if event_type == "payment.captured" and gw_order_id and gw_payment_id:
        pay_order = PaymentOrder.objects.select_related("order").filter(gateway_order_id=gw_order_id).first()
        if pay_order and pay_order.status != PaymentOrder.Status.PAID:
            PaymentTransaction.objects.get_or_create(
                gateway_payment_id=gw_payment_id,
                defaults={
                    "payment_order": pay_order,
                    "order": pay_order.order,
                    "method": entity.get("method", "online"),
                    "amount": pay_order.amount,
                    "status": PaymentTransaction.Status.CAPTURED,
                    "is_signature_verified": True,
                    "raw_payload": payload,
                    "captured_at": timezone.now(),
                },
            )
            pay_order.status = PaymentOrder.Status.PAID
            pay_order.save(update_fields=["status", "updated_at"])
            pay_order.order.payment_status = Order.PaymentStatus.PAID
            if pay_order.order.status == Order.Status.PENDING:
                pay_order.order.status = Order.Status.CONFIRMED
            pay_order.order.save(update_fields=["payment_status", "status", "updated_at"])
            _generate_and_upload_invoice(pay_order.order)

    webhook_rec.processed = True
    webhook_rec.save(update_fields=["processed"])
    return {"event_id": event_id, "status": "processed"}


@transaction.atomic
def issue_order_refund(*, order_id: int, amount: Decimal, reason: str, admin_user: User) -> Refund:
    order = Order.objects.select_for_update().filter(id=order_id).first()
    if not order:
        raise ValidationError({"order_id": "Order not found."})

    tx = (
        PaymentTransaction.objects.filter(order=order, status=PaymentTransaction.Status.CAPTURED)
        .order_by("-created_at")
        .first()
    )
    if not tx:
        raise ValidationError({"order_id": "No captured online payment transaction found for this order."})

    if amount > tx.amount:
        raise ValidationError({"amount": f"Refund amount cannot exceed captured transaction amount ({tx.amount})."})

    refund = Refund.objects.create(
        order=order,
        transaction=tx,
        gateway_refund_id=f"rfnd_{uuid.uuid4().hex[:14]}",
        amount=amount,
        reason=reason.strip(),
        status=Refund.Status.PROCESSED,
        initiated_by=admin_user,
        processed_at=timezone.now(),
    )

    if amount == tx.amount:
        tx.status = PaymentTransaction.Status.REFUNDED
        tx.save(update_fields=["status"])
        order.payment_status = Order.PaymentStatus.REFUNDED
    else:
        order.payment_status = Order.PaymentStatus.PARTIALLY_REFUNDED
    order.save(update_fields=["payment_status", "updated_at"])

    OrderStatusHistory.objects.create(
        order=order,
        status=order.status,
        note=f"Refund of INR {amount} processed ({refund.gateway_refund_id}): {reason.strip()}",
        changed_by=admin_user,
    )
    return refund


@transaction.atomic
def create_subscription_plan(*, validated_data: dict) -> SubscriptionPlan:
    name = validated_data["name"].strip()
    if SubscriptionPlan.objects.filter(name__iexact=name).exists():
        raise ValidationError({"name": "A subscription plan with this name already exists."})
    code = f"{slugify(name)[:45]}-{uuid.uuid4().hex[:4]}"
    return SubscriptionPlan.objects.create(
        name=name,
        code=code,
        description=validated_data.get("description", ""),
        price=validated_data["price"],
        duration_days=validated_data.get("duration_days", 30),
        max_active_products=validated_data.get("max_active_products", 50),
        commission_discount_percent=validated_data.get("commission_discount_percent", Decimal("0.00")),
        featured_listing_quota=validated_data.get("featured_listing_quota", 0),
        is_active=validated_data.get("is_active", True),
    )


@transaction.atomic
def subscribe_seller_to_plan(*, seller: SellerProfile, validated_data: dict) -> SellerSubscription:
    plan = SubscriptionPlan.objects.filter(id=validated_data["plan_id"], is_active=True).first()
    if not plan:
        raise ValidationError({"plan_id": "Invalid or inactive subscription plan."})

    SellerSubscription.objects.filter(
        seller=seller,
        status=SellerSubscription.Status.ACTIVE,
    ).update(status=SellerSubscription.Status.CANCELLED)

    now = timezone.now()
    pay_ref = validated_data.get("payment_reference") or f"sub_pay_{uuid.uuid4().hex[:12]}"
    return SellerSubscription.objects.create(
        seller=seller,
        plan=plan,
        status=SellerSubscription.Status.ACTIVE,
        amount_paid=plan.price,
        payment_reference=pay_ref,
        starts_at=now,
        expires_at=now + timedelta(days=plan.duration_days),
        auto_renew=validated_data.get("auto_renew", False),
    )
