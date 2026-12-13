from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import SellerProfile, User
from promotions.models import Coupon, CouponUsage, FlashDeal


@transaction.atomic
def create_coupon(*, validated_data: dict, actor: User, seller: SellerProfile | None = None) -> Coupon:
    return Coupon.objects.create(
        seller=seller,
        created_by=actor,
        **validated_data,
    )


def evaluate_coupon_discount(*, code: str, user: User, cart_subtotal: Decimal) -> dict:
    now = timezone.now()
    coupon = Coupon.objects.filter(code=code.strip().upper(), is_active=True).first()
    if not coupon:
        raise ValidationError({"code": "Invalid or inactive coupon code."})

    if now < coupon.valid_from or now > coupon.valid_until:
        raise ValidationError({"code": "This coupon has expired or is not yet active."})

    if coupon.times_used >= coupon.usage_limit_total:
        raise ValidationError({"code": "This coupon has reached its maximum redemption limit."})

    user_uses = CouponUsage.objects.filter(coupon=coupon, user=user).count()
    if user_uses >= coupon.usage_limit_per_user:
        raise ValidationError({"code": "You have already used this coupon the maximum allowed times."})

    if cart_subtotal < coupon.min_order_amount:
        raise ValidationError(
            {"code": f"Minimum order subtotal of INR {coupon.min_order_amount} is required for this coupon."}
        )

    if coupon.discount_type == Coupon.DiscountType.PERCENTAGE:
        discount = (cart_subtotal * coupon.discount_value / Decimal("100.00")).quantize(Decimal("0.01"))
        if coupon.max_discount_amount is not None:
            discount = min(discount, coupon.max_discount_amount)
    else:
        discount = min(coupon.discount_value, cart_subtotal)

    final_subtotal = max(Decimal("0.00"), cart_subtotal - discount)
    return {
        "coupon_id": coupon.id,
        "code": coupon.code,
        "title": coupon.title,
        "discount_amount": f"{discount:.2f}",
        "payable_subtotal": f"{final_subtotal:.2f}",
    }


@transaction.atomic
def create_flash_deal(*, validated_data: dict, actor: User) -> FlashDeal:
    return FlashDeal.objects.create(
        created_by=actor,
        **validated_data,
    )
