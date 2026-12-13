from decimal import Decimal
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.models import SellerProfile, User
from accounts.serializers import SellerDocumentOutputSerializer, UserMeOutputSerializer
from adminpanel.models import AuditLog, PlatformCommission, PlatformSettings, SystemBanner
from common.storage.s3 import s3_service


# ==============================================================================
# SHARED PAGINATED FILTER INPUT SERIALIZERS
# ==============================================================================
class UserFilterListInputSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    role = serializers.ChoiceField(choices=User.Role.choices, required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False, allow_null=True)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class SellerFilterListInputSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    verification_status = serializers.ChoiceField(
        choices=SellerProfile.VerificationStatus.choices,
        required=False,
        allow_null=True,
    )
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


# ==============================================================================
# #SA SUPERADMIN SERIALIZERS
# ==============================================================================
class SuperAdminCreateAdminSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    role = serializers.ChoiceField(
        choices=[User.Role.ADMIN, User.Role.SUPERADMIN],
        default=User.Role.ADMIN,
    )

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("User with this email already exists.")
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value


class CommissionUpsertSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=PlatformCommission.Scope.choices, default=PlatformCommission.Scope.GLOBAL)
    product_type_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    seller_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    commission_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
    )
    fixed_fee = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.00"),
        default=Decimal("0.00"),
    )
    is_active = serializers.BooleanField(default=True)


class CommissionOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    scope = serializers.CharField(read_only=True)
    product_type_id = serializers.IntegerField(read_only=True, allow_null=True)
    seller_id = serializers.IntegerField(source="seller.id", read_only=True, allow_null=True)
    commission_percent = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    fixed_fee = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class PlatformSettingsSerializer(serializers.Serializer):
    platform_name = serializers.CharField(max_length=120, required=False)
    support_email = serializers.EmailField(required=False)
    support_phone = serializers.CharField(max_length=20, required=False)
    default_currency = serializers.CharField(max_length=10, required=False)
    default_commission_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
        required=False,
    )
    min_payout_amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )
    auto_approve_sellers = serializers.BooleanField(required=False)
    auto_approve_products = serializers.BooleanField(required=False)
    maintenance_mode = serializers.BooleanField(required=False)


class PlatformSettingsOutputSerializer(serializers.Serializer):
    platform_name = serializers.CharField(read_only=True)
    support_email = serializers.EmailField(read_only=True)
    support_phone = serializers.CharField(read_only=True)
    default_currency = serializers.CharField(read_only=True)
    default_commission_percent = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    min_payout_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    auto_approve_sellers = serializers.BooleanField(read_only=True)
    auto_approve_products = serializers.BooleanField(read_only=True)
    maintenance_mode = serializers.BooleanField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class AuditLogFilterInputSerializer(serializers.Serializer):
    action = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    actor_role = serializers.ChoiceField(choices=User.Role.choices, required=False, allow_null=True)
    target_model = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20)


class AuditLogOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)
    actor_role = serializers.CharField(read_only=True)
    action = serializers.CharField(read_only=True)
    target_model = serializers.CharField(read_only=True)
    target_id = serializers.CharField(read_only=True)
    summary = serializers.CharField(read_only=True)
    metadata = serializers.JSONField(read_only=True)
    ip_address = serializers.CharField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


# ==============================================================================
# #A ADMIN SERIALIZERS
# ==============================================================================
class AdminUserStatusSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class AdminSellerDetailOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    user = UserMeOutputSerializer(read_only=True)
    store_name = serializers.CharField(read_only=True)
    store_slug = serializers.SlugField(read_only=True)
    business_name = serializers.CharField(read_only=True)
    gstin = serializers.CharField(read_only=True)
    pan_number = serializers.CharField(read_only=True)
    bank_account_name = serializers.CharField(read_only=True)
    bank_account_number = serializers.CharField(read_only=True)
    bank_ifsc = serializers.CharField(read_only=True)
    verification_status = serializers.CharField(read_only=True)
    rejection_reason = serializers.CharField(read_only=True)
    documents = SellerDocumentOutputSerializer(many=True, read_only=True)
    verified_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


class AdminSellerVerifySerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            SellerProfile.VerificationStatus.APPROVED,
            SellerProfile.VerificationStatus.REJECTED,
            SellerProfile.VerificationStatus.SUSPENDED,
        ]
    )
    rejection_reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict) -> dict:
        if attrs["decision"] in {
            SellerProfile.VerificationStatus.REJECTED,
            SellerProfile.VerificationStatus.SUSPENDED,
        } and not attrs.get("rejection_reason", "").strip():
            raise serializers.ValidationError(
                {"rejection_reason": "A reason is required when rejecting or suspending a seller."}
            )
        return attrs


class SystemBannerCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=180)
    subtitle = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    image = serializers.ImageField()
    target_url = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    placement = serializers.ChoiceField(choices=SystemBanner.Placement.choices, default=SystemBanner.Placement.HOME_HERO)
    is_active = serializers.BooleanField(default=True)
    sort_order = serializers.IntegerField(min_value=0, default=0)


class SystemBannerUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=180, required=False)
    subtitle = serializers.CharField(max_length=300, required=False, allow_blank=True)
    target_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    placement = serializers.ChoiceField(choices=SystemBanner.Placement.choices, required=False)
    is_active = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)


class SystemBannerOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)
    subtitle = serializers.CharField(read_only=True)
    image_s3_key = serializers.CharField(read_only=True)
    image_url = serializers.SerializerMethodField()
    target_url = serializers.CharField(read_only=True)
    placement = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    sort_order = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)

    def get_image_url(self, obj: SystemBanner) -> str | None:
        return s3_service.get_public_url(obj.image_s3_key)
