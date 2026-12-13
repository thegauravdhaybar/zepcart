from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Address, CustomerProfile, OTPChallenge, SellerDocument, SellerProfile, User
from accounts.selectors import get_seller_documents, get_user_addresses, get_user_by_email
from accounts.serializers import (
    AddressInputSerializer,
    AddressOutputSerializer,
    AddressUpdateSerializer,
    AvatarUploadSerializer,
    ChangePasswordSerializer,
    CustomerProfileOutputSerializer,
    CustomerProfileSerializer,
    LoginSerializer,
    LogoutSerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    SellerDocumentOutputSerializer,
    SellerDocumentUploadSerializer,
    SellerProfileOutputSerializer,
    SellerProfileUpsertSerializer,
    SuperAdminUserRoleStatusSerializer,
    TokenRefreshInputSerializer,
    UserMeOutputSerializer,
)
from accounts.services import (
    create_customer_address,
    generate_tokens_for_user,
    issue_otp_challenge,
    login_with_credentials,
    register_user,
    update_customer_address,
    upload_seller_kyc_document,
    upload_user_avatar,
    verify_otp_challenge,
)
from common.permissions import IsAdminOrSuperAdmin, IsCustomer, IsSellerUser, IsSuperAdmin
from common.responses import api_response
from common.storage.s3 import s3_service
from common.throttles import LoginRateThrottle, OTPSendRateThrottle, OTPVerifyRateThrottle


# ==============================================================================
# SHARED AUTHENTICATION & ACCOUNT APIs (#SA #A #S #C)
# ==============================================================================
class RegisterAPIView(APIView):
    """#S #C Public registration for Customer and Seller accounts."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Registration validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user, otp_code = register_user(serializer.validated_data)
        tokens = generate_tokens_for_user(user)
        payload = {
            "user": UserMeOutputSerializer(user).data,
            "tokens": tokens,
        }
        if settings.OTP_DEBUG_ECHO:
            payload["debug_otp"] = otp_code

        return api_response(
            message="Account created. Please verify your email OTP.",
            data=payload,
            status_code=status.HTTP_201_CREATED,
        )


class SendOTPAPIView(APIView):
    """#SA #A #S #C Request a 6-digit OTP challenge."""
    permission_classes = [AllowAny]
    throttle_classes = [OTPSendRateThrottle]

    def post(self, request):
        serializer = OTPRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid OTP request.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        identifier = serializer.validated_data["identifier"].strip().lower()
        purpose = serializer.validated_data["purpose"]
        user = get_user_by_email(identifier) if "@" in identifier else User.objects.filter(phone=identifier).first()

        _, otp_code = issue_otp_challenge(identifier=identifier, purpose=purpose, user=user)
        data = {"identifier": identifier, "purpose": purpose, "expires_in": settings.OTP_EXPIRY_SECONDS}
        if settings.OTP_DEBUG_ECHO:
            data["debug_otp"] = otp_code

        return api_response(message="OTP sent successfully.", data=data)


class VerifyOTPAPIView(APIView):
    """#SA #A #S #C Verify a 6-digit OTP challenge."""
    permission_classes = [AllowAny]
    throttle_classes = [OTPVerifyRateThrottle]

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid OTP payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        challenge = verify_otp_challenge(
            identifier=serializer.validated_data["identifier"],
            purpose=serializer.validated_data["purpose"],
            otp_code=serializer.validated_data["otp_code"],
        )
        data = {"verified": True, "purpose": challenge.purpose}
        if challenge.user:
            data["user"] = UserMeOutputSerializer(challenge.user).data
            data["tokens"] = generate_tokens_for_user(challenge.user)

        return api_response(message="OTP verified successfully.", data=data)


class LoginAPIView(APIView):
    """#SA #A #S #C Email + password JWT login."""
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid login credentials.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user, tokens = login_with_credentials(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
        )
        return api_response(
            message="Login successful.",
            data={
                "user": UserMeOutputSerializer(user).data,
                "tokens": tokens,
            },
        )


class RefreshTokenAPIView(APIView):
    """#SA #A #S #C Rotate JWT refresh token."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = TokenRefreshInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Refresh token required.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            old_refresh = RefreshToken(serializer.validated_data["refresh"])
            user_id = old_refresh.get("user_id")
            user = get_object_or_404(User, id=user_id, is_active=True)
            old_refresh.blacklist()
            tokens = generate_tokens_for_user(user)
        except TokenError:
            return api_response(
                success=False,
                message="Invalid or expired refresh token.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        return api_response(message="Token refreshed.", data={"tokens": tokens})


class LogoutAPIView(APIView):
    """#SA #A #S #C Blacklist refresh token on logout."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Refresh token required.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            pass
        return api_response(message="Logged out successfully.")


class PasswordResetRequestAPIView(APIView):
    """#SA #A #S #C Request password reset OTP."""
    permission_classes = [AllowAny]
    throttle_classes = [OTPSendRateThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid email.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        email = serializer.validated_data["email"].strip().lower()
        user = get_user_by_email(email)
        data = {"email": email}
        if user:
            _, otp_code = issue_otp_challenge(
                identifier=email,
                purpose=OTPChallenge.Purpose.RESET_PASSWORD,
                user=user,
            )
            if settings.OTP_DEBUG_ECHO:
                data["debug_otp"] = otp_code

        return api_response(
            message="If the account exists, a password reset OTP has been sent.",
            data=data,
        )


class PasswordResetConfirmAPIView(APIView):
    """#SA #A #S #C Confirm OTP and set new password."""
    permission_classes = [AllowAny]
    throttle_classes = [OTPVerifyRateThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Password reset validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        email = serializer.validated_data["email"].strip().lower()
        user = get_object_or_404(User, email=email, is_active=True)
        verify_otp_challenge(
            identifier=email,
            purpose=OTPChallenge.Purpose.RESET_PASSWORD,
            otp_code=serializer.validated_data["otp_code"],
        )
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return api_response(message="Password has been reset successfully.")


class ChangePasswordAPIView(APIView):
    """#SA #A #S #C Authenticated password change."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if not request.user.check_password(serializer.validated_data["old_password"]):
            return api_response(
                success=False,
                message="Current password is incorrect.",
                errors={"old_password": ["Current password is incorrect."]},
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        return api_response(message="Password updated successfully.")


class MeAPIView(APIView):
    """#SA #A #S #C Current authenticated user summary (also powers /api/auth/me/)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return api_response(
            message="Authenticated user profile retrieved.",
            data=UserMeOutputSerializer(request.user).data,
        )


class AvatarUploadAPIView(APIView):
    """#SA #A #S #C Upload profile avatar to S3."""
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid image file.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        s3_key = upload_user_avatar(user=request.user, image_file=serializer.validated_data["avatar"])
        return api_response(
            message="Profile avatar uploaded.",
            data={
                "s3_key": s3_key,
                "avatar_url": s3_service.get_public_url(s3_key),
            },
        )


# ==============================================================================
# #C CUSTOMER PROFILE & ADDRESS APIs
# ==============================================================================
class CustomerProfileAPIView(APIView):
    """#C Customer profile retrieval and updates."""
    permission_classes = [IsCustomer]

    def get(self, request):
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        return api_response(data=CustomerProfileOutputSerializer(profile).data)

    def patch(self, request):
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        serializer = CustomerProfileSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        user_fields = []
        if "full_name" in data:
            request.user.full_name = data["full_name"].strip()
            user_fields.append("full_name")
        if "phone" in data:
            request.user.phone = data["phone"] or None
            user_fields.append("phone")
        if user_fields:
            request.user.save(update_fields=user_fields + ["updated_at"])

        profile_fields = []
        for field in ("date_of_birth", "gender", "preferred_language"):
            if field in data:
                setattr(profile, field, data[field])
                profile_fields.append(field)
        if profile_fields:
            profile.save(update_fields=profile_fields + ["updated_at"])

        return api_response(
            message="Customer profile updated.",
            data=CustomerProfileOutputSerializer(profile).data,
        )


class CustomerAddressListCreateAPIView(APIView):
    """#C List all saved addresses (GET) or create a new address (POST)."""
    permission_classes = [IsCustomer]

    def get(self, request):
        addresses = get_user_addresses(request.user)
        return api_response(data=AddressOutputSerializer(addresses, many=True).data)

    def post(self, request):
        serializer = AddressInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Address validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        address = create_customer_address(user=request.user, validated_data=serializer.validated_data)
        return api_response(
            message="Address saved.",
            data=AddressOutputSerializer(address).data,
            status_code=status.HTTP_201_CREATED,
        )


class CustomerAddressDetailAPIView(APIView):
    """#C Update or delete a specific customer address."""
    permission_classes = [IsCustomer]

    def patch(self, request, address_id: int):
        address = get_object_or_404(Address, id=address_id, user=request.user)
        serializer = AddressUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Address update failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        updated = update_customer_address(address=address, validated_data=serializer.validated_data)
        return api_response(message="Address updated.", data=AddressOutputSerializer(updated).data)

    def delete(self, request, address_id: int):
        address = get_object_or_404(Address, id=address_id, user=request.user)
        address.delete()
        return api_response(message="Address deleted.")


# ==============================================================================
# #S SELLER PROFILE & KYC DOCUMENT APIs
# ==============================================================================
class SellerProfileAPIView(APIView):
    """#S Seller store profile retrieval and updates."""
    permission_classes = [IsSellerUser]

    def get(self, request):
        profile = get_object_or_404(SellerProfile, user=request.user)
        return api_response(data=SellerProfileOutputSerializer(profile).data)

    def patch(self, request):
        profile = get_object_or_404(SellerProfile, user=request.user)
        serializer = SellerProfileUpsertSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Seller profile validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        for field, value in serializer.validated_data.items():
            setattr(profile, field, value)
        profile.save()
        return api_response(
            message="Seller profile updated.",
            data=SellerProfileOutputSerializer(profile).data,
        )


class SellerDocumentListCreateAPIView(APIView):
    """#S List seller KYC documents (GET) or upload a private KYC document to S3 (POST)."""
    permission_classes = [IsSellerUser]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        seller = get_object_or_404(SellerProfile, user=request.user)
        docs = get_seller_documents(seller)
        return api_response(data=SellerDocumentOutputSerializer(docs, many=True).data)

    def post(self, request):
        seller = get_object_or_404(SellerProfile, user=request.user)
        serializer = SellerDocumentUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="KYC document validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        doc = upload_seller_kyc_document(
            seller=seller,
            document_type=serializer.validated_data["document_type"],
            file_obj=serializer.validated_data["file"],
        )
        return api_response(
            message="KYC document uploaded securely to S3.",
            data=SellerDocumentOutputSerializer(doc).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerDocumentDeleteAPIView(APIView):
    """#S Remove a pending/rejected KYC document and delete from S3."""
    permission_classes = [IsSellerUser]

    def delete(self, request, doc_id: int):
        seller = get_object_or_404(SellerProfile, user=request.user)
        doc = get_object_or_404(SellerDocument, id=doc_id, seller=seller)
        if doc.status == SellerDocument.Status.APPROVED:
            return api_response(
                success=False,
                message="Approved KYC documents cannot be deleted.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        s3_key = doc.s3_key
        with transaction.atomic():
            doc.delete()
            transaction.on_commit(lambda: s3_service.delete_object(s3_key))
        return api_response(message="KYC document deleted.")


# ==============================================================================
# #A ADMIN USER INSPECTION API
# ==============================================================================
class AdminUserDetailAPIView(APIView):
    """#A Admin lookup of a specific user account."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request, user_id: int):
        user = get_object_or_404(User, id=user_id)
        return api_response(data=UserMeOutputSerializer(user).data)


# ==============================================================================
# #SA SUPERADMIN ROLE & STATUS OVERRIDE API
# ==============================================================================
class SuperAdminUserRoleStatusAPIView(APIView):
    """#SA Superadmin-only role assignment and account activation toggle."""
    permission_classes = [IsSuperAdmin]

    def patch(self, request, user_id: int):
        target_user = get_object_or_404(User, id=user_id)
        serializer = SuperAdminUserRoleStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        update_fields = []
        if "role" in data:
            target_user.role = data["role"]
            target_user.is_staff = data["role"] in {User.Role.ADMIN, User.Role.SUPERADMIN}
            update_fields.extend(["role", "is_staff"])
        if "is_active" in data:
            target_user.is_active = data["is_active"]
            update_fields.append("is_active")

        if update_fields:
            target_user.save(update_fields=update_fields + ["updated_at"])

        return api_response(
            message="User role/status updated by Superadmin.",
            data=UserMeOutputSerializer(target_user).data,
        )
