from django.db.models import Q, QuerySet
from accounts.models import SellerProfile, User
from orders.models import Order, ReturnRequest


def _base_order_queryset() -> QuerySet[Order]:
    return Order.objects.select_related(
        "customer",
        "shipping_method",
        "shipping_address",
    ).prefetch_related(
        "items",
        "items__seller",
        "status_history",
        "shipments",
        "shipments__tracking_events",
        "return_requests",
    )


def filter_customer_orders(customer: User, filters: dict) -> QuerySet[Order]:
    qs = _base_order_queryset().filter(customer=customer)
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    return qs.order_by("-created_at")


def filter_seller_orders(seller: SellerProfile, filters: dict) -> QuerySet[Order]:
    qs = _base_order_queryset().filter(items__seller=seller).distinct()
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(order_number__icontains=q) | Q(shipping_address__recipient_name__icontains=q))
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    return qs.order_by("-created_at")


def filter_admin_orders(filters: dict) -> QuerySet[Order]:
    qs = _base_order_queryset()
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(order_number__icontains=q)
            | Q(customer__email__icontains=q)
            | Q(shipping_address__recipient_name__icontains=q)
        )
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    if filters.get("payment_status"):
        qs = qs.filter(payment_status=filters["payment_status"])
    if filters.get("seller_id"):
        qs = qs.filter(items__seller_id=filters["seller_id"]).distinct()
    return qs.order_by("-created_at")


def filter_return_requests(filters: dict, seller: SellerProfile | None = None) -> QuerySet[ReturnRequest]:
    qs = ReturnRequest.objects.select_related("order", "order_item", "customer", "seller").order_by("-created_at")
    if seller is not None:
        qs = qs.filter(seller=seller)
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    return qs
