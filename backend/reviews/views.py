from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from accounts.models import User
from adminpanel.services import record_audit_log
from common.pagination import paginate_queryset
from common.permissions import IsAdminOrSuperAdmin, IsApprovedSeller, IsCustomer, IsSuperAdmin
from common.responses import api_response
from common.storage.s3 import s3_service
from common.throttles import SearchListRateThrottle
from reviews.models import Notification, ProductReview
from reviews.selectors import filter_admin_reviews, filter_product_reviews, get_user_notifications
from reviews.serializers import (
    AdminBroadcastNotificationSerializer,
    AdminReviewFilterSerializer,
    AdminReviewModerateSerializer,
    DeviceTokenRegisterSerializer,
    NotificationOutputSerializer,
    ProductReviewCreateSerializer,
    ProductReviewFilterListSerializer,
    ProductReviewOutputSerializer,
)
from reviews.services import (
    create_verified_product_review,
    moderate_product_review,
    recalculate_product_rating,
    register_user_device_token,
    send_in_app_notification,
)


# ==============================================================================
# #SA SUPERADMIN REVIEW PURGE API
# ==============================================================================
class SuperAdminDeleteReviewAPIView(APIView):
    """#SA Superadmin permanently deletes a review, purges S3 photos, and recalculates rating."""
    permission_classes = [IsSuperAdmin]

    def delete(self, request, review_id: int):
        review = get_object_or_404(ProductReview.objects.select_related("product").prefetch_related("images"), id=review_id)
        product = review.product
        s3_keys = list(review.images.values_list("s3_key", flat=True))

        with transaction.atomic():
            review.delete()
            recalculate_product_rating(product)
            transaction.on_commit(lambda: s3_service.delete_objects(s3_keys))

        record_audit_log(
            request=request,
            action="SUPERADMIN_DELETE_REVIEW",
            target_model="reviews.ProductReview",
            target_id=review_id,
            summary=f"Deleted review #{review_id} on '{product.title}'",
        )
        return api_response(message="Review deleted and product rating updated.")


# ==============================================================================
# #A ADMIN REVIEW MODERATION & NOTIFICATION DISPATCH APIs
# ==============================================================================
class AdminReviewFilterListAPIView(APIView):
    """#A Admin filtered product review moderation queue (POST for filter body)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = AdminReviewFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid review filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_admin_reviews(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Reviews fetched.",
            data={
                "results": ProductReviewOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminReviewModerateAPIView(APIView):
    """#A Admin approves or rejects a review and updates product rating summary."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request, review_id: int):
        review = get_object_or_404(ProductReview.objects.select_related("product"), id=review_id)
        serializer = AdminReviewModerateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Moderation validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        updated = moderate_product_review(
            review=review,
            moderation_status=serializer.validated_data["moderation_status"],
            moderation_note=serializer.validated_data.get("moderation_note", ""),
        )
        record_audit_log(
            request=request,
            action=f"REVIEW_{updated.moderation_status}",
            target_model="reviews.ProductReview",
            target_id=review.id,
            summary=f"Review #{review.id} marked {updated.moderation_status}",
        )
        return api_response(
            message=f"Review marked as {updated.moderation_status}.",
            data=ProductReviewOutputSerializer(updated).data,
        )


class AdminSendNotificationAPIView(APIView):
    """#A Admin dispatches an in-app notification to a user."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request):
        serializer = AdminBroadcastNotificationSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Notification validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        data = serializer.validated_data
        target_user = get_object_or_404(User, id=data["user_id"])
        notif = send_in_app_notification(
            user=target_user,
            category=data["category"],
            title=data["title"],
            message=data["message"],
            action_url=data.get("action_url", ""),
        )
        return api_response(
            message="Notification sent.",
            data=NotificationOutputSerializer(notif).data,
            status_code=status.HTTP_201_CREATED,
        )


# ==============================================================================
# #S SELLER PRODUCT REVIEWS VIEW API
# ==============================================================================
class SellerProductReviewListAPIView(APIView):
    """#S Seller views approved customer reviews for their own products (POST)."""
    permission_classes = [IsApprovedSeller]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = ProductReviewFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_product_reviews(filters["product_id"], filters.get("rating")).filter(
            product__seller=request.user.seller_profile
        )
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Seller product reviews fetched.",
            data={
                "results": ProductReviewOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


# ==============================================================================
# #C CUSTOMER & SHARED NOTIFICATION / REVIEW APIs
# ==============================================================================
class CustomerProductReviewCreateAPIView(APIView):
    """#C Verified buyer submits a product review with optional S3 photos."""
    permission_classes = [IsCustomer]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        serializer = ProductReviewCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Review validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        review = create_verified_product_review(
            customer=request.user,
            validated_data=serializer.validated_data,
        )
        refreshed = ProductReview.objects.select_related("customer", "product").prefetch_related("images").get(id=review.id)
        return api_response(
            message="Product review submitted.",
            data=ProductReviewOutputSerializer(refreshed).data,
            status_code=status.HTTP_201_CREATED,
        )


class CustomerProductReviewFilterListAPIView(APIView):
    """#C Public/Customer filtered product reviews list (POST for rating filter & pagination)."""
    permission_classes = [AllowAny]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = ProductReviewFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid review filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_product_reviews(filters["product_id"], filters.get("rating"))
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Product reviews fetched.",
            data={
                "results": ProductReviewOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class UserNotificationListAPIView(APIView):
    """#SA #A #S #C Retrieve authenticated user's in-app notifications."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        unread_only = request.query_params.get("unread_only", "").lower() == "true"
        qs = get_user_notifications(request.user, unread_only=unread_only)
        unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
        return api_response(
            data={
                "unread_count": unread_count,
                "results": NotificationOutputSerializer(qs[:50], many=True).data,
            }
        )


class UserNotificationMarkReadAPIView(APIView):
    """#SA #A #S #C Mark a single notification or all notifications as read."""
    permission_classes = [IsAuthenticated]

    def post(self, request, notification_id: int):
        notif = get_object_or_404(Notification, id=notification_id, user=request.user)
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = timezone.now()
            notif.save(update_fields=["is_read", "read_at"])
        return api_response(message="Notification marked as read.", data=NotificationOutputSerializer(notif).data)


class UserDeviceTokenRegisterAPIView(APIView):
    """#SA #A #S #C Register Web/Android/iOS push notification token."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DeviceTokenRegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid device token payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        dt = register_user_device_token(
            user=request.user,
            platform=serializer.validated_data["platform"],
            token=serializer.validated_data["token"],
        )
        return api_response(
            message="Device token registered.",
            data={"id": dt.id, "platform": dt.platform},
            status_code=status.HTTP_201_CREATED,
        )
