from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from adminpanel.services import record_audit_log
from common.pagination import paginate_queryset
from common.permissions import IsAdminOrSuperAdmin, IsApprovedSeller, IsCustomer, IsSuperAdmin
from common.responses import api_response
from common.throttles import SearchListRateThrottle
from promotions.models import Coupon, FlashDeal
from promotions.selectors import filter_coupons, get_live_flash_deals
from promotions.serializers import (
    CouponApplyPreviewSerializer,
    CouponCreateSerializer,
    CouponFilterListSerializer,
    CouponOutputSerializer,
    FlashDealCreateSerializer,
    FlashDealOutputSerializer,
)
from promotions.services import create_coupon, create_flash_deal, evaluate_coupon_discount


# ==============================================================================
# #SA SUPERADMIN PROMOTIONS OVERRIDE APIs
# ==============================================================================
class SuperAdminDisableAllExpiredCouponsAPIView(APIView):
    """#SA Superadmin bulk-deactivates all expired coupons across the platform."""
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        updated_count = Coupon.objects.filter(is_active=True, valid_until__lt=timezone.now()).update(is_active=False)
        record_audit_log(
            request=request,
            action="SUPERADMIN_PURGE_EXPIRED_COUPONS",
            target_model="promotions.Coupon",
            target_id="BULK",
            summary=f"Deactivated {updated_count} expired coupon(s)",
        )
        return api_response(message=f"Deactivated {updated_count} expired coupon(s).")


# ==============================================================================
# #A ADMIN COUPONS & FLASH DEALS APIs
# ==============================================================================
class AdminCouponCreateAPIView(APIView):
    """#A Admin creates a platform-wide discount coupon."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request):
        serializer = CouponCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Coupon validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        coupon = create_coupon(validated_data=serializer.validated_data, actor=request.user, seller=None)
        record_audit_log(
            request=request,
            action="CREATE_PLATFORM_COUPON",
            target_model="promotions.Coupon",
            target_id=coupon.id,
            summary=f"Created platform coupon {coupon.code}",
        )
        return api_response(
            message="Platform coupon created.",
            data=CouponOutputSerializer(coupon).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminCouponFilterListAPIView(APIView):
    """#A Admin filtered coupons directory (POST for filter payload)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = CouponFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_coupons(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Coupons retrieved.",
            data={
                "results": CouponOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminFlashDealListCreateAPIView(APIView):
    """#A List all flash deals (GET) or schedule a new flash deal (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        deals = FlashDeal.objects.select_related("product").prefetch_related("product__images").all()
        return api_response(data=FlashDealOutputSerializer(deals, many=True).data)

    def post(self, request):
        serializer = FlashDealCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Flash deal validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        deal = create_flash_deal(validated_data=serializer.validated_data, actor=request.user)
        record_audit_log(
            request=request,
            action="CREATE_FLASH_DEAL",
            target_model="promotions.FlashDeal",
            target_id=deal.id,
            summary=f"Created flash deal '{deal.title}'",
        )
        return api_response(
            message="Flash deal created.",
            data=FlashDealOutputSerializer(deal).data,
            status_code=status.HTTP_201_CREATED,
        )


# ==============================================================================
# #S SELLER STORE COUPON APIs
# ==============================================================================
class SellerCouponCreateAPIView(APIView):
    """#S Approved Seller creates a store-specific promo coupon."""
    permission_classes = [IsApprovedSeller]

    def post(self, request):
        serializer = CouponCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Seller coupon validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        coupon = create_coupon(
            validated_data=serializer.validated_data,
            actor=request.user,
            seller=request.user.seller_profile,
        )
        return api_response(
            message="Seller coupon created.",
            data=CouponOutputSerializer(coupon).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerCouponFilterListAPIView(APIView):
    """#S Seller filtered list of their store coupons (POST for filter payload)."""
    permission_classes = [IsApprovedSeller]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = CouponFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_coupons(filters, seller=request.user.seller_profile)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Seller coupons fetched.",
            data={
                "results": CouponOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


# ==============================================================================
# #C CUSTOMER PROMOTIONS, COUPON PREVIEW & FLASH DEALS APIs
# ==============================================================================
class CustomerFlashDealListAPIView(APIView):
    """#C Public/Customer simple GET list of currently live flash deals."""
    permission_classes = [AllowAny]

    def get(self, request):
        deals = get_live_flash_deals()
        return api_response(data=FlashDealOutputSerializer(deals, many=True).data)


class CustomerCouponValidateAPIView(APIView):
    """#C Customer validates a promo code and previews discount amount at checkout."""
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = CouponApplyPreviewSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid coupon preview request.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        result = evaluate_coupon_discount(
            code=serializer.validated_data["code"],
            user=request.user,
            cart_subtotal=serializer.validated_data["cart_subtotal"],
        )
        return api_response(message="Coupon is valid.", data=result)
