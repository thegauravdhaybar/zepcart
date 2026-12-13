from django.db.models import Q, QuerySet
from payments.models import PaymentTransaction, Refund, SellerSubscription


def filter_admin_transactions(filters: dict) -> QuerySet[PaymentTransaction]:
    qs = PaymentTransaction.objects.select_related("order", "payment_order", "order__customer").order_by("-created_at")
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(gateway_payment_id__icontains=q)
            | Q(order__order_number__icontains=q)
            | Q(order__customer__email__icontains=q)
        )
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    return qs


def filter_admin_refunds(filters: dict) -> QuerySet[Refund]:
    qs = Refund.objects.select_related("order", "transaction", "initiated_by").order_by("-created_at")
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    return qs


def get_active_seller_subscription(seller) -> SellerSubscription | None:
    return (
        SellerSubscription.objects.select_related("plan")
        .filter(seller=seller, status=SellerSubscription.Status.ACTIVE)
        .order_by("-expires_at")
        .first()
    )
