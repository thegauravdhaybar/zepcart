from django.db import transaction
from django.utils import timezone

from accounts.models import SellerDocument, SellerProfile, User
from adminpanel.models import AuditLog, PlatformCommission, PlatformSettings, SystemBanner
from common.storage.s3 import s3_service


def record_audit_log(
    *,
    request,
    action: str,
    target_model: str,
    target_id: int | str,
    summary: str = "",
    metadata: dict | None = None,
) -> AuditLog:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    ip_addr = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
    actor = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    return AuditLog.objects.create(
        actor=actor,
        actor_role=getattr(actor, "role", "SYSTEM"),
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        summary=summary[:500],
        metadata=metadata or {},
        ip_address=ip_addr,
    )


@transaction.atomic
def create_admin_user(*, validated_data: dict) -> User:
    return User.objects.create_user(
        email=validated_data["email"],
        full_name=validated_data["full_name"].strip(),
        password=validated_data["password"],
        role=validated_data["role"],
        is_staff=True,
        is_superuser=(validated_data["role"] == User.Role.SUPERADMIN),
        is_email_verified=True,
    )


@transaction.atomic
def verify_seller_kyc(
    *,
    seller: SellerProfile,
    decision: str,
    rejection_reason: str,
    admin_user: User,
) -> SellerProfile:
    seller.verification_status = decision
    seller.rejection_reason = "" if decision == SellerProfile.VerificationStatus.APPROVED else rejection_reason.strip()
    seller.verified_by = admin_user
    seller.verified_at = timezone.now()
    seller.save(update_fields=["verification_status", "rejection_reason", "verified_by", "verified_at", "updated_at"])

    if decision == SellerProfile.VerificationStatus.APPROVED:
        seller.documents.filter(status=SellerDocument.Status.PENDING).update(status=SellerDocument.Status.APPROVED)
    elif decision == SellerProfile.VerificationStatus.REJECTED:
        seller.documents.filter(status=SellerDocument.Status.PENDING).update(
            status=SellerDocument.Status.REJECTED,
            remarks=rejection_reason.strip()[:300],
        )
    return seller


@transaction.atomic
def create_system_banner(*, validated_data: dict, actor: User) -> SystemBanner:
    image_file = validated_data.pop("image")
    s3_key = s3_service.upload_fileobj(
        file_obj=image_file,
        folder="banners",
        entity_id=actor.id,
        allowed_mime_types=s3_service.ALLOWED_IMAGE_TYPES,
        is_public=True,
    )
    return SystemBanner.objects.create(
        image_s3_key=s3_key,
        created_by=actor,
        **validated_data,
    )


@transaction.atomic
def upsert_commission_rule(*, validated_data: dict, actor: User) -> PlatformCommission:
    scope = validated_data["scope"]
    lookup = {"scope": scope}
    if scope == PlatformCommission.Scope.CATEGORY:
        lookup["product_type_id"] = validated_data.get("product_type_id")
    elif scope == PlatformCommission.Scope.SELLER:
        lookup["seller_id"] = validated_data.get("seller_id")

    rule, _ = PlatformCommission.objects.update_or_create(
        **lookup,
        defaults={
            "product_type_id": validated_data.get("product_type_id"),
            "seller_id": validated_data.get("seller_id"),
            "commission_percent": validated_data["commission_percent"],
            "fixed_fee": validated_data["fixed_fee"],
            "is_active": validated_data["is_active"],
            "updated_by": actor,
        },
    )
    return rule


@transaction.atomic
def update_platform_settings(*, validated_data: dict, actor: User) -> PlatformSettings:
    settings_obj = PlatformSettings.get_solo()
    for field, val in validated_data.items():
        setattr(settings_obj, field, val)
    settings_obj.updated_by = actor
    settings_obj.save()
    return settings_obj
