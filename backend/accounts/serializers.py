from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.models import Address, CustomerProfile, OTPChallenge, SellerDocument, SellerProfile, User
from common.storage.s3 import s3_service
from common.validators import validate_gstin, validate_pan, validate_phone_number


# ==============================================================================
# SHARED AUTH SERIALIZERS (#SA #A #S #C)
# ==============================================================================
class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    role = serializers.ChoiceField(
        choices=[User.Role.CUSTOMER, User.Role.SELLER],
        default=User.Role.CUSTOMER,
    )
    # Optional seller onboarding fields when role == SELLER
    store_name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    business_name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    gstin = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_phone(self, value: str) -> str:
        if not value or not value.strip():
            return ""
        cleaned = validate_phone_number(value)
        if User.objects.filter(phone=cleaned).exists():
            raise serializers.ValidationError("An account with this phone number already exists.")
        return cleaned

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def validate_gstin(self, value: str) -> str:
        return validate_gstin(value)

    def validate(self, attrs: dict) -> dict:
        if attrs["role"] == User.Role.SELLER:
            store_name = attrs.get("store_name", "").strip()
            business_name = attrs.get("business_name", "").strip()
            if not store_name:
                raise serializers.ValidationError({"store_name": "Store name is required for seller registration."})
            if not business_name:
                raise serializers.ValidationError({"business_name": "Business legal name is required for seller registration."})
            if SellerProfile.objects.filter(store_name__iexact=store_name).exists():
                raise serializers.ValidationError({"store_name": "This store name is already taken."})
        return attrs


class OTPRequestSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)
    purpose = serializers.ChoiceField(choices=OTPChallenge.Purpose.choices)


class OTPVerifySerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)
    purpose = serializers.ChoiceField(choices=OTPChallenge.Purpose.choices)
    otp_code = serializers.RegexField(regex=r"^\d{6}$", error_messages={"invalid": "OTP must be a 6-digit code."})


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(write_only=True)


class TokenRefreshInputSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)


class PasswordResetConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    otp_code = serializers.RegexField(regex=r"^\d{6}$")
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value


class AvatarUploadSerializer(serializers.Serializer):
    avatar = serializers.ImageField()


class UserMeOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)
    phone = serializers.CharField(read_only=True, allow_null=True)
    full_name = serializers.CharField(read_only=True)
    role = serializers.CharField(read_only=True)
    avatar_url = serializers.SerializerMethodField()
    is_email_verified = serializers.BooleanField(read_only=True)
    is_phone_verified = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    seller_verification_status = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)

    def get_avatar_url(self, obj: User) -> str | None:
        return s3_service.get_public_url(obj.avatar_s3_key)

    def get_seller_verification_status(self, obj: User) -> str | None:
        if obj.role != User.Role.SELLER:
            return None
        profile = getattr(obj, "seller_profile", None)
        return profile.verification_status if profile else None


# ==============================================================================
# #C CUSTOMER SERIALIZERS
# ==============================================================================
class CustomerProfileSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    gender = serializers.ChoiceField(choices=CustomerProfile.Gender.choices, required=False)
    preferred_language = serializers.CharField(max_length=16, required=False)

    def validate_phone(self, value: str) -> str:
        if not value or not value.strip():
            return ""
        return validate_phone_number(value)


class CustomerProfileOutputSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True, allow_null=True)
    avatar_url = serializers.SerializerMethodField()
    date_of_birth = serializers.DateField(read_only=True, allow_null=True)
    gender = serializers.CharField(read_only=True)
    preferred_language = serializers.CharField(read_only=True)

    def get_avatar_url(self, obj: CustomerProfile) -> str | None:
        return s3_service.get_public_url(obj.user.avatar_s3_key)


class AddressInputSerializer(serializers.Serializer):
    label = serializers.ChoiceField(choices=Address.Label.choices, default=Address.Label.HOME)
    recipient_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=20)
    line1 = serializers.CharField(max_length=255)
    line2 = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=100)
    state = serializers.CharField(max_length=100)
    postal_code = serializers.CharField(max_length=20)
    country = serializers.CharField(max_length=80, default="India")
    is_default = serializers.BooleanField(default=False)

    def validate_phone(self, value: str) -> str:
        return validate_phone_number(value)


class AddressUpdateSerializer(serializers.Serializer):
    label = serializers.ChoiceField(choices=Address.Label.choices, required=False)
    recipient_name = serializers.CharField(max_length=150, required=False)
    phone = serializers.CharField(max_length=20, required=False)
    line1 = serializers.CharField(max_length=255, required=False)
    line2 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False)
    state = serializers.CharField(max_length=100, required=False)
    postal_code = serializers.CharField(max_length=20, required=False)
    country = serializers.CharField(max_length=80, required=False)
    is_default = serializers.BooleanField(required=False)

    def validate_phone(self, value: str) -> str:
        return validate_phone_number(value)


class AddressOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    label = serializers.CharField(read_only=True)
    recipient_name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    line1 = serializers.CharField(read_only=True)
    line2 = serializers.CharField(read_only=True)
    city = serializers.CharField(read_only=True)
    state = serializers.CharField(read_only=True)
    postal_code = serializers.CharField(read_only=True)
    country = serializers.CharField(read_only=True)
    is_default = serializers.BooleanField(read_only=True)


# ==============================================================================
# #S SELLER SERIALIZERS
# ==============================================================================
class SellerProfileUpsertSerializer(serializers.Serializer):
    store_name = serializers.CharField(max_length=160, required=False)
    business_name = serializers.CharField(max_length=200, required=False)
    gstin = serializers.CharField(max_length=15, required=False, allow_blank=True)
    pan_number = serializers.CharField(max_length=10, required=False, allow_blank=True)
    bank_account_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    bank_account_number = serializers.CharField(max_length=32, required=False, allow_blank=True)
    bank_ifsc = serializers.CharField(max_length=15, required=False, allow_blank=True)

    def validate_gstin(self, value: str) -> str:
        return validate_gstin(value)

    def validate_pan_number(self, value: str) -> str:
        return validate_pan(value)


class SellerProfileOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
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
    verified_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)


class SellerDocumentUploadSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(choices=SellerDocument.DocumentType.choices)
    file = serializers.FileField()


class SellerDocumentOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    document_type = serializers.CharField(read_only=True)
    s3_key = serializers.CharField(read_only=True)
    original_filename = serializers.CharField(read_only=True)
    signed_url = serializers.SerializerMethodField()
    status = serializers.CharField(read_only=True)
    remarks = serializers.CharField(read_only=True)
    uploaded_at = serializers.DateTimeField(read_only=True)

    def get_signed_url(self, obj: SellerDocument) -> str:
        return s3_service.generate_presigned_download_url(obj.s3_key, expires_in=900)


# ==============================================================================
# #SA SUPERADMIN USER ROLE SERIALIZER
# ==============================================================================
class SuperAdminUserRoleStatusSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=User.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)
