from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from accounts.models import SellerProfile, User
from accounts.serializers import UserMeOutputSerializer
from adminpanel.models import PlatformCommission, PlatformSettings, SystemBanner
from adminpanel.selectors import (
    filter_audit_logs_queryset,
    filter_sellers_queryset,
    filter_users_queryset,
    get_active_banners,
)
from adminpanel.serializers import (
    AdminSellerDetailOutputSerializer,
    AdminSellerVerifySerializer,
    AdminUserStatusSerializer,
    AuditLogFilterInputSerializer,
    AuditLogOutputSerializer,
    CommissionOutputSerializer,
    CommissionUpsertSerializer,
    PlatformSettingsOutputSerializer,
    PlatformSettingsSerializer,
    SellerFilterListInputSerializer,
    SuperAdminCreateAdminSerializer,
    SystemBannerCreateSerializer,
    SystemBannerOutputSerializer,
    SystemBannerUpdateSerializer,
    UserFilterListInputSerializer,
)
from adminpanel.services import (
    create_admin_user,
    create_system_banner,
    record_audit_log,
    update_platform_settings,
    upsert_commission_rule,
    verify_seller_kyc,
)
from common.pagination import paginate_queryset
from common.permissions import IsAdminOrSuperAdmin, IsSuperAdmin
from common.responses import api_response
from common.storage.s3 import s3_service
from common.throttles import SearchListRateThrottle


# ==============================================================================
# #SA SUPERADMIN CONTROL PLANE APIs
# ==============================================================================
class SuperAdminCreateAdminAPIView(APIView):
    """#SA Superadmin creates a new Admin or Superadmin operator."""
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        serializer = SuperAdminCreateAdminSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        new_admin = create_admin_user(validated_data=serializer.validated_data)
        record_audit_log(
            request=request,
            action="CREATE_ADMIN_USER",
            target_model="accounts.User",
            target_id=new_admin.id,
            summary=f"Created {new_admin.role} account for {new_admin.email}",
        )
        return api_response(
            message=f"{new_admin.role} account created.",
            data=UserMeOutputSerializer(new_admin).data,
            status_code=status.HTTP_201_CREATED,
        )


class SuperAdminAdminListAPIView(APIView):
    """#SA Filtered list of ADMIN & SUPERADMIN accounts (POST for filter payload)."""
    permission_classes = [IsSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = UserFilterListInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_users_queryset(filters).filter(role__in=[User.Role.ADMIN, User.Role.SUPERADMIN])
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Admin users fetched.",
            data={
                "results": UserMeOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class SuperAdminCommissionListCreateAPIView(APIView):
    """#SA View all commission rules (GET) or upsert a commission rule (POST)."""
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        rules = PlatformCommission.objects.all()
        return api_response(data=CommissionOutputSerializer(rules, many=True).data)

    def post(self, request):
        serializer = CommissionUpsertSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid commission rule.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        rule = upsert_commission_rule(validated_data=serializer.validated_data, actor=request.user)
        record_audit_log(
            request=request,
            action="UPSERT_COMMISSION_RULE",
            target_model="adminpanel.PlatformCommission",
            target_id=rule.id,
            summary=f"Set {rule.scope} commission to {rule.commission_percent}%",
        )
        return api_response(
            message="Commission rule saved.",
            data=CommissionOutputSerializer(rule).data,
        )


class SuperAdminPlatformSettingsAPIView(APIView):
    """#SA Read (GET) or update (PATCH) global platform settings."""
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        settings_obj = PlatformSettings.get_solo()
        return api_response(data=PlatformSettingsOutputSerializer(settings_obj).data)

    def patch(self, request):
        serializer = PlatformSettingsSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid platform settings.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        updated = update_platform_settings(validated_data=serializer.validated_data, actor=request.user)
        record_audit_log(
            request=request,
            action="UPDATE_PLATFORM_SETTINGS",
            target_model="adminpanel.PlatformSettings",
            target_id=updated.id,
            summary="Updated global platform configuration",
        )
        return api_response(
            message="Platform settings updated.",
            data=PlatformSettingsOutputSerializer(updated).data,
        )


class SuperAdminAuditLogListAPIView(APIView):
    """#SA Filtered audit trail query (POST for filter payload)."""
    permission_classes = [IsSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = AuditLogFilterInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid audit log filters.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        filters = serializer.validated_data
        qs = filter_audit_logs_queryset(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Audit logs fetched.",
            data={
                "results": AuditLogOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


# ==============================================================================
# #A ADMIN OPERATIONS APIs (Accessible by ADMIN & SUPERADMIN)
# ==============================================================================
class AdminDashboardAPIView(APIView):
    """#A Platform operations overview metrics."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        data = {
            "total_users": User.objects.count(),
            "total_customers": User.objects.filter(role=User.Role.CUSTOMER).count(),
            "total_sellers": SellerProfile.objects.count(),
            "pending_seller_kyc": SellerProfile.objects.filter(
                verification_status=SellerProfile.VerificationStatus.PENDING
            ).count(),
            "approved_sellers": SellerProfile.objects.filter(
                verification_status=SellerProfile.VerificationStatus.APPROVED
            ).count(),
            "active_banners": SystemBanner.objects.filter(is_active=True).count(),
        }
        return api_response(message="Admin dashboard metrics retrieved.", data=data)


class AdminUserFilterListAPIView(APIView):
    """#A Filtered & paginated user search (POST for filter body)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = UserFilterListInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid user filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        filters = serializer.validated_data
        qs = filter_users_queryset(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Users retrieved.",
            data={
                "results": UserMeOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminUserStatusAPIView(APIView):
    """#A Activate or suspend non-superadmin users."""
    permission_classes = [IsAdminOrSuperAdmin]

    def patch(self, request, user_id: int):
        target_user = get_object_or_404(User, id=user_id)
        if target_user.role == User.Role.SUPERADMIN and request.user.role != User.Role.SUPERADMIN:
            return api_response(
                success=False,
                message="Only a Superadmin can modify another Superadmin account.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = AdminUserStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        target_user.is_active = serializer.validated_data["is_active"]
        target_user.save(update_fields=["is_active", "updated_at"])

        record_audit_log(
            request=request,
            action="USER_STATUS_CHANGED",
            target_model="accounts.User",
            target_id=target_user.id,
            summary=f"Set is_active={target_user.is_active}. {serializer.validated_data.get('reason', '')}".strip(),
        )
        return api_response(
            message="User status updated.",
            data=UserMeOutputSerializer(target_user).data,
        )


class AdminSellerFilterListAPIView(APIView):
    """#A Filtered seller KYC queue & directory (POST for filter body)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = SellerFilterListInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid seller filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        filters = serializer.validated_data
        qs = filter_sellers_queryset(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Sellers retrieved.",
            data={
                "results": AdminSellerDetailOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminSellerDetailAPIView(APIView):
    """#A Inspect seller profile and 15-min signed S3 KYC document links."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request, seller_id: int):
        seller = get_object_or_404(
            SellerProfile.objects.select_related("user").prefetch_related("documents"),
            id=seller_id,
        )
        return api_response(data=AdminSellerDetailOutputSerializer(seller).data)


class AdminSellerVerifyAPIView(APIView):
    """#A Approve, reject, or suspend seller KYC."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request, seller_id: int):
        seller = get_object_or_404(SellerProfile.objects.select_related("user"), id=seller_id)
        serializer = AdminSellerVerifySerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Verification decision validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        decision = serializer.validated_data["decision"]
        reason = serializer.validated_data.get("rejection_reason", "")
        updated_seller = verify_seller_kyc(
            seller=seller,
            decision=decision,
            rejection_reason=reason,
            admin_user=request.user,
        )

        record_audit_log(
            request=request,
            action=f"SELLER_KYC_{decision}",
            target_model="accounts.SellerProfile",
            target_id=seller.id,
            summary=f"Seller '{seller.store_name}' marked as {decision}. {reason}".strip(),
        )
        return api_response(
            message=f"Seller verification status updated to {decision}.",
            data=AdminSellerDetailOutputSerializer(updated_seller).data,
        )


class AdminBannerListCreateAPIView(APIView):
    """#A List all banners (GET) or upload a new promotional banner to S3 (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        banners = SystemBanner.objects.all()
        return api_response(data=SystemBannerOutputSerializer(banners, many=True).data)

    def post(self, request):
        serializer = SystemBannerCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Banner validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        banner = create_system_banner(validated_data=serializer.validated_data, actor=request.user)
        record_audit_log(
            request=request,
            action="CREATE_SYSTEM_BANNER",
            target_model="adminpanel.SystemBanner",
            target_id=banner.id,
            summary=f"Created banner '{banner.title}'",
        )
        return api_response(
            message="Promotional banner created.",
            data=SystemBannerOutputSerializer(banner).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminBannerDetailAPIView(APIView):
    """#A Update or delete a promotional banner (cleans up S3 asset on delete)."""
    permission_classes = [IsAdminOrSuperAdmin]

    def patch(self, request, banner_id: int):
        banner = get_object_or_404(SystemBanner, id=banner_id)
        serializer = SystemBannerUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Banner update validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        for field, val in serializer.validated_data.items():
            setattr(banner, field, val)
        banner.save()
        return api_response(
            message="Banner updated.",
            data=SystemBannerOutputSerializer(banner).data,
        )

    def delete(self, request, banner_id: int):
        banner = get_object_or_404(SystemBanner, id=banner_id)
        s3_key = banner.image_s3_key
        with transaction.atomic():
            banner.delete()
            transaction.on_commit(lambda: s3_service.delete_object(s3_key))
        return api_response(message="Banner deleted.")


# ==============================================================================
# #C CUSTOMER PUBLIC STOREFRONT BANNERS API
# ==============================================================================
class CustomerActiveBannerListAPIView(APIView):
    """#C Public/Customer active storefront banners."""
    permission_classes = [AllowAny]

    def get(self, request):
        placement = request.query_params.get("placement")
        banners = get_active_banners(placement=placement)
        return api_response(data=SystemBannerOutputSerializer(banners, many=True).data)
