from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from adminpanel.services import record_audit_log
from common.pagination import paginate_queryset
from common.permissions import IsAdminOrSuperAdmin, IsApprovedSeller, IsCustomer, IsSuperAdmin
from common.responses import api_response
from common.throttles import SearchListRateThrottle
from orders.models import Order
from payments.models import Invoice, SubscriptionPlan
from payments.selectors import (
    filter_admin_refunds,
    filter_admin_transactions,
    get_active_seller_subscription,
)
from payments.serializers import (
    AdminRefundCreateSerializer,
    AdminRefundFilterSerializer,
    AdminTransactionFilterSerializer,
    InvoiceOutputSerializer,
    PaymentOrderOutputSerializer,
    PaymentTransactionOutputSerializer,
    RazorpayOrderCreateSerializer,
    RazorpayPaymentVerifySerializer,
    RefundOutputSerializer,
    SellerSubscribeInputSerializer,
    SellerSubscriptionOutputSerializer,
    SubscriptionPlanCreateSerializer,
    SubscriptionPlanOutputSerializer,
)
from payments.services import (
    create_razorpay_payment_order,
    create_subscription_plan,
    issue_order_refund,
    process_razorpay_webhook,
    subscribe_seller_to_plan,
    verify_and_capture_razorpay_payment,
)


# ==============================================================================
# #SA SUPERADMIN SUBSCRIPTION PLAN MANAGEMENT APIs
# ==============================================================================
class SuperAdminSubscriptionPlanListCreateAPIView(APIView):
    """#SA Superadmin lists all plans (GET) or creates a new seller subscription plan (POST)."""
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        plans = SubscriptionPlan.objects.all()
        return api_response(data=SubscriptionPlanOutputSerializer(plans, many=True).data)

    def post(self, request):
        serializer = SubscriptionPlanCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Subscription plan validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        plan = create_subscription_plan(validated_data=serializer.validated_data)
        record_audit_log(
            request=request,
            action="CREATE_SUBSCRIPTION_PLAN",
            target_model="payments.SubscriptionPlan",
            target_id=plan.id,
            summary=f"Created seller plan '{plan.name}' at INR {plan.price}",
        )
        return api_response(
            message="Subscription plan created.",
            data=SubscriptionPlanOutputSerializer(plan).data,
            status_code=status.HTTP_201_CREATED,
        )


# ==============================================================================
# #A ADMIN TRANSACTIONS & REFUNDS APIs
# ==============================================================================
class AdminTransactionFilterListAPIView(APIView):
    """#A Admin filtered payment transactions ledger (POST for filter payload)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = AdminTransactionFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid transaction filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_admin_transactions(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Transactions retrieved.",
            data={
                "results": PaymentTransactionOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminRefundCreateAPIView(APIView):
    """#A Admin processes a full or partial refund for a paid order."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request):
        serializer = AdminRefundCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Refund validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        refund = issue_order_refund(
            order_id=serializer.validated_data["order_id"],
            amount=serializer.validated_data["amount"],
            reason=serializer.validated_data["reason"],
            admin_user=request.user,
        )
        record_audit_log(
            request=request,
            action="ISSUE_ORDER_REFUND",
            target_model="payments.Refund",
            target_id=refund.id,
            summary=f"Issued refund {refund.gateway_refund_id} of INR {refund.amount}",
        )
        return api_response(
            message="Refund processed successfully.",
            data=RefundOutputSerializer(refund).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminRefundFilterListAPIView(APIView):
    """#A Admin filtered refunds history (POST for filter payload)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = AdminRefundFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid refund filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_admin_refunds(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Refunds retrieved.",
            data={
                "results": RefundOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


# ==============================================================================
# #S SELLER SUBSCRIPTION PLANS & ACTIVE ENTITLEMENT APIs
# ==============================================================================
class SellerSubscriptionPlanListAPIView(APIView):
    """#S Simple GET list of active subscription plans available to sellers."""
    permission_classes = [IsApprovedSeller]

    def get(self, request):
        plans = SubscriptionPlan.objects.filter(is_active=True)
        return api_response(data=SubscriptionPlanOutputSerializer(plans, many=True).data)


class SellerSubscriptionCurrentAPIView(APIView):
    """#S Retrieve current active subscription (GET) or subscribe/upgrade plan (POST)."""
    permission_classes = [IsApprovedSeller]

    def get(self, request):
        sub = get_active_seller_subscription(request.user.seller_profile)
        return api_response(data=SellerSubscriptionOutputSerializer(sub).data if sub else None)

    def post(self, request):
        serializer = SellerSubscribeInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Subscription validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        sub = subscribe_seller_to_plan(
            seller=request.user.seller_profile,
            validated_data=serializer.validated_data,
        )
        return api_response(
            message=f"Subscribed to {sub.plan.name} plan.",
            data=SellerSubscriptionOutputSerializer(sub).data,
            status_code=status.HTTP_201_CREATED,
        )


# ==============================================================================
# #C CUSTOMER RAZORPAY CHECKOUT, VERIFICATION, WEBHOOK & INVOICE APIs
# ==============================================================================
class CustomerRazorpayOrderCreateAPIView(APIView):
    """#C Create a Razorpay payment order for an unpaid customer order."""
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = RazorpayOrderCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid order ID.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        pay_order = create_razorpay_payment_order(
            customer=request.user,
            order_id=serializer.validated_data["order_id"],
        )
        return api_response(
            message="Razorpay payment order initialized.",
            data=PaymentOrderOutputSerializer(pay_order).data,
            status_code=status.HTTP_201_CREATED,
        )


class CustomerRazorpayVerifyAPIView(APIView):
    """#C Verify Razorpay HMAC signature, capture payment, and generate S3 PDF invoice."""
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = RazorpayPaymentVerifySerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Payment verification payload invalid.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        data = serializer.validated_data
        tx, invoice = verify_and_capture_razorpay_payment(
            customer=request.user,
            razorpay_order_id=data["razorpay_order_id"],
            razorpay_payment_id=data["razorpay_payment_id"],
            razorpay_signature=data["razorpay_signature"],
            method=data.get("method", "upi"),
        )
        return api_response(
            message="Payment verified and invoice generated.",
            data={
                "transaction": PaymentTransactionOutputSerializer(tx).data,
                "invoice": InvoiceOutputSerializer(invoice).data,
            },
        )


class CustomerOrderInvoiceAPIView(APIView):
    """#C Download/view tax invoice with 15-minute presigned S3 URL."""
    permission_classes = [IsCustomer]

    def get(self, request, order_id: int):
        order = get_object_or_404(Order, id=order_id, customer=request.user)
        invoice = get_object_or_404(Invoice, order=order)
        return api_response(data=InvoiceOutputSerializer(invoice).data)


class RazorpayWebhookAPIView(APIView):
    """#C #S Public HMAC-verified Razorpay server-to-server webhook receiver."""
    permission_classes = [AllowAny]

    def post(self, request):
        sig_header = request.META.get("HTTP_X_RAZORPAY_SIGNATURE", "")
        result = process_razorpay_webhook(raw_body=request.body, signature_header=sig_header)
        return api_response(message="Webhook processed.", data=result)
