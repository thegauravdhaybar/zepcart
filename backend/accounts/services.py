import hashlib
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Address, CustomerProfile, OTPChallenge, SellerDocument, SellerProfile, User
from common.storage.s3 import s3_service


def _hash_otp(identifier: str, purpose: str, otp_code: str) -> str:
    raw = f"{settings.SECRET_KEY}:{identifier.strip().lower()}:{purpose}:{otp_code}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_otp_challenge(*, identifier: str, purpose: str, user: User | None = None) -> tuple[OTPChallenge, str]:
    normalized_id = identifier.strip().lower()
    OTPChallenge.objects.filter(
        identifier=normalized_id,
        purpose=purpose,
        is_used=False,
    ).update(is_used=True)

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    expires_at = timezone.now() + timedelta(seconds=settings.OTP_EXPIRY_SECONDS)

    challenge = OTPChallenge.objects.create(
        user=user,
        identifier=normalized_id,
        purpose=purpose,
        code_hash=_hash_otp(normalized_id, purpose, otp_code),
        expires_at=expires_at,
    )

    if "@" in normalized_id:
        send_mail(
            subject=f"Zepcart Verification Code ({purpose})",
            message=f"Your Zepcart verification code is {otp_code}. Valid for {settings.OTP_EXPIRY_SECONDS // 60} minutes.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[normalized_id],
            fail_silently=True,
        )

    return challenge, otp_code


def verify_otp_challenge(*, identifier: str, purpose: str, otp_code: str) -> OTPChallenge:
    normalized_id = identifier.strip().lower()
    challenge = (
        OTPChallenge.objects.filter(
            identifier=normalized_id,
            purpose=purpose,
            is_used=False,
        )
        .order_by("-created_at")
        .first()
    )

    if not challenge:
        raise ValidationError({"otp_code": "No active OTP challenge found. Request a new code."})

    if timezone.now() > challenge.expires_at:
        challenge.is_used = True
        challenge.save(update_fields=["is_used"])
        raise ValidationError({"otp_code": "OTP has expired. Please request a new code."})

    if challenge.attempts >= challenge.max_attempts:
        challenge.is_used = True
        challenge.save(update_fields=["is_used"])
        raise ValidationError({"otp_code": "Maximum verification attempts exceeded."})

    expected_hash = _hash_otp(normalized_id, purpose, otp_code)
    if not secrets.compare_digest(challenge.code_hash, expected_hash):
        challenge.attempts += 1
        challenge.save(update_fields=["attempts"])
        raise ValidationError({"otp_code": "Invalid OTP code."})

    challenge.is_used = True
    challenge.save(update_fields=["is_used"])

    if challenge.user and "@" in normalized_id and not challenge.user.is_email_verified:
        challenge.user.is_email_verified = True
        challenge.user.save(update_fields=["is_email_verified", "updated_at"])

    return challenge


@transaction.atomic
def register_user(validated_data: dict) -> tuple[User, str]:
    role = validated_data["role"]
    phone_val = validated_data.get("phone") or None

    user = User.objects.create_user(
        email=validated_data["email"],
        phone=phone_val,
        full_name=validated_data["full_name"].strip(),
        password=validated_data["password"],
        role=role,
    )

    if role == User.Role.CUSTOMER:
        CustomerProfile.objects.create(user=user)
    elif role == User.Role.SELLER:
        store_name = validated_data["store_name"].strip()
        base_slug = slugify(store_name)[:150] or "store"
        unique_slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
        SellerProfile.objects.create(
            user=user,
            store_name=store_name,
            store_slug=unique_slug,
            business_name=validated_data["business_name"].strip(),
            gstin=validated_data.get("gstin", "").strip(),
        )

    _, otp_code = issue_otp_challenge(
        identifier=user.email,
        purpose=OTPChallenge.Purpose.REGISTER,
        user=user,
    )
    return user, otp_code


def generate_tokens_for_user(user: User) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["email"] = user.email
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


def login_with_credentials(*, email: str, password: str) -> tuple[User, dict[str, str]]:
    user = authenticate(email=email.strip().lower(), password=password)
    if not user:
        raise AuthenticationFailed("Invalid email or password.")
    if not user.is_active:
        raise AuthenticationFailed("This account has been deactivated.")
    tokens = generate_tokens_for_user(user)
    return user, tokens


@transaction.atomic
def upload_user_avatar(*, user: User, image_file) -> str:
    old_key = user.avatar_s3_key
    new_key = s3_service.upload_fileobj(
        file_obj=image_file,
        folder="avatars",
        entity_id=user.id,
        allowed_mime_types=s3_service.ALLOWED_IMAGE_TYPES,
        is_public=True,
    )
    user.avatar_s3_key = new_key
    user.save(update_fields=["avatar_s3_key", "updated_at"])
    if old_key:
        transaction.on_commit(lambda: s3_service.delete_object(old_key))
    return new_key


@transaction.atomic
def create_customer_address(*, user: User, validated_data: dict) -> Address:
    if validated_data.get("is_default") or not Address.objects.filter(user=user).exists():
        Address.objects.filter(user=user, is_default=True).update(is_default=False)
        validated_data["is_default"] = True
    return Address.objects.create(user=user, **validated_data)


@transaction.atomic
def update_customer_address(*, address: Address, validated_data: dict) -> Address:
    if validated_data.get("is_default"):
        Address.objects.filter(user=address.user, is_default=True).exclude(id=address.id).update(is_default=False)
    for field, val in validated_data.items():
        setattr(address, field, val)
    address.save()
    return address


@transaction.atomic
def upload_seller_kyc_document(*, seller: SellerProfile, document_type: str, file_obj) -> SellerDocument:
    s3_key = s3_service.upload_fileobj(
        file_obj=file_obj,
        folder="seller-kyc",
        entity_id=seller.id,
        allowed_mime_types=s3_service.ALLOWED_DOC_TYPES,
        is_public=False,  # Private KYC bucket object accessed via presigned GET URL
    )
    return SellerDocument.objects.create(
        seller=seller,
        document_type=document_type,
        s3_key=s3_key,
        original_filename=getattr(file_obj, "name", "")[:255],
    )
