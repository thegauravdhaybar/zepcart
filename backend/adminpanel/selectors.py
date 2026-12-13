from django.db.models import Q, QuerySet
from accounts.models import SellerProfile, User
from adminpanel.models import AuditLog, SystemBanner


def filter_users_queryset(filters: dict) -> QuerySet[User]:
    qs = User.objects.all().order_by("-created_at")
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q) | Q(phone__icontains=q))
    role = filters.get("role")
    if role:
        qs = qs.filter(role=role)
    is_active = filters.get("is_active")
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    return qs


def filter_sellers_queryset(filters: dict) -> QuerySet[SellerProfile]:
    qs = SellerProfile.objects.select_related("user", "verified_by").prefetch_related("documents").order_by("-created_at")
    q = (filters.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(store_name__icontains=q)
            | Q(business_name__icontains=q)
            | Q(user__email__icontains=q)
            | Q(gstin__icontains=q)
        )
    status_val = filters.get("verification_status")
    if status_val:
        qs = qs.filter(verification_status=status_val)
    return qs


def filter_audit_logs_queryset(filters: dict) -> QuerySet[AuditLog]:
    qs = AuditLog.objects.select_related("actor").order_by("-created_at")
    action = (filters.get("action") or "").strip()
    if action:
        qs = qs.filter(action__icontains=action)
    actor_role = filters.get("actor_role")
    if actor_role:
        qs = qs.filter(actor_role=actor_role)
    target_model = (filters.get("target_model") or "").strip()
    if target_model:
        qs = qs.filter(target_model__icontains=target_model)
    return qs


def get_active_banners(placement: str | None = None) -> QuerySet[SystemBanner]:
    qs = SystemBanner.objects.filter(is_active=True).order_by("sort_order", "-created_at")
    if placement:
        qs = qs.filter(placement=placement)
    return qs
