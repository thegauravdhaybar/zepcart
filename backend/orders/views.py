from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from adminpanel.services import record_audit_log
from common.pagination import paginate_queryset
from common.permissions import IsAdminOrSuperAdmin, IsApprovedSeller, IsCustomer, IsSuperAdmin
from common.responses import api_response
from common.throttles import SearchListRateThrottle
from orders.models import Order, OrderItem, OrderStatusHistory, ReturnRequest, Shipment, ShippingMethod
from orders.selectors import (
    _base_order_queryset,
    filter_admin_orders,
    filter_customer_orders,
    filter_return_requests,
    filter_seller_orders,
)
from orders.serializers import (
    AdminOrderFilterSerializer,
    AdminReturnResolveSerializer,
    CheckoutInputSerializer,
    CustomerOrderCancelSerializer,
    CustomerOrderFilterSerializer,
    CustomerReturnCreateSerializer,
    OrderOutputSerializer,
    ReturnFilterSerializer,
    ReturnRequestOutputSerializer,
    SellerOrderFilterSerializer,
    SellerOrderItemStatusSerializer,
    ShipmentCreateSerializer,
    ShipmentOutputSerializer,
    ShipmentTrackingAddSerializer,
    ShipmentTrackingOutputSerializer,
    ShippingMethodCreateSerializer,
    ShippingMethodOutputSerializer,
    ShippingMethodUpdateSerializer,
    SuperAdminForceOrderStatusSerializer,
)
from orders.services import (
    add_shipment_tracking_event,
    cancel_customer_order,
    checkout_customer_cart,
    create_customer_return_request,
    create_seller_shipment,
    create_shipping_method,
    resolve_return_request,
)


# ==============================================================================
# #SA SUPERADMIN ORDER OVERRIDE APIs
# ==============================================================================
class SuperAdminForceOrderStatusAPIView(APIView):
    """#SA Superadmin forcefully overrides order/payment state with immutable audit log."""
    permission_classes = [IsSuperAdmin]

    def post(self, request, order_id: int):
        order = get_object_or_404(_base_order_queryset(), id=order_id)
        serializer = SuperAdminForceOrderStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid override payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        order.status = data["status"]
        update_fields = ["status", "updated_at"]
        if "payment_status" in data:
            order.payment_status = data["payment_status"]
            update_fields.append("payment_status")
        order.save(update_fields=update_fields)

        OrderStatusHistory.objects.create(
            order=order,
            status=order.status,
            note=f"[SUPERADMIN OVERRIDE] {data['reason']}",
            changed_by=request.user,
        )
        record_audit_log(
            request=request,
            action="SUPERADMIN_FORCE_ORDER_STATUS",
            target_model="orders.Order",
            target_id=order.id,
            summary=f"Order {order.order_number} forced to {order.status}. Reason: {data['reason']}",
        )
        refreshed = _base_order_queryset().get(id=order.id)
        return api_response(message="Order status overridden by Superadmin.", data=OrderOutputSerializer(refreshed).data)


# ==============================================================================
# #A ADMIN SHIPPING, ORDER OVERSIGHT & RETURN RESOLUTION APIs
# ==============================================================================
class AdminShippingMethodListCreateAPIView(APIView):
    """#A List all shipping methods (GET) or create a new shipping method (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        methods = ShippingMethod.objects.all()
        return api_response(data=ShippingMethodOutputSerializer(methods, many=True).data)

    def post(self, request):
        serializer = ShippingMethodCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Shipping method validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        method = create_shipping_method(validated_data=serializer.validated_data)
        record_audit_log(
            request=request,
            action="CREATE_SHIPPING_METHOD",
            target_model="orders.ShippingMethod",
            target_id=method.id,
            summary=f"Created shipping method '{method.name}'",
        )
        return api_response(
            message="Shipping method created.",
            data=ShippingMethodOutputSerializer(method).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminShippingMethodDetailAPIView(APIView):
    """#A Update shipping method rates or active flag."""
    permission_classes = [IsAdminOrSuperAdmin]

    def patch(self, request, method_id: int):
        method = get_object_or_404(ShippingMethod, id=method_id)
        serializer = ShippingMethodUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Shipping method update failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        for field, val in serializer.validated_data.items():
            setattr(method, field, val)
        method.save()
        return api_response(message="Shipping method updated.", data=ShippingMethodOutputSerializer(method).data)


class AdminOrderFilterListAPIView(APIView):
    """#A Admin filtered & paginated orders search (POST for filter body)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = AdminOrderFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid order filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_admin_orders(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Orders retrieved.",
            data={
                "results": OrderOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminOrderDetailAPIView(APIView):
    """#A Admin full inspection of any platform order."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request, order_id: int):
        order = get_object_or_404(_base_order_queryset(), id=order_id)
        return api_response(data=OrderOutputSerializer(order).data)


class AdminReturnFilterListAPIView(APIView):
    """#A Admin filtered return requests queue (POST for filter body)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = ReturnFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid return filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_return_requests(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Return requests retrieved.",
            data={
                "results": ReturnRequestOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminReturnResolveAPIView(APIView):
    """#A Admin approves/rejects/refunds a customer return request."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request, return_id: int):
        ret_req = get_object_or_404(ReturnRequest.objects.select_related("order", "order_item"), id=return_id)
        serializer = AdminReturnResolveSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Return resolution validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        resolved = resolve_return_request(
            return_req=ret_req,
            decision=serializer.validated_data["decision"],
            resolution_note=serializer.validated_data.get("resolution_note", ""),
            restock_inventory=serializer.validated_data.get("restock_inventory", True),
            admin_user=request.user,
        )
        record_audit_log(
            request=request,
            action=f"RETURN_{resolved.status}",
            target_model="orders.ReturnRequest",
            target_id=resolved.id,
            summary=f"Return #{resolved.id} marked {resolved.status}",
        )
        return api_response(
            message=f"Return request marked as {resolved.status}.",
            data=ReturnRequestOutputSerializer(resolved).data,
        )


# ==============================================================================
# #S SELLER ORDER FULFILLMENT, SHIPMENTS & RETURNS APIs
# ==============================================================================
class SellerOrderFilterListAPIView(APIView):
    """#S Seller filtered list of orders containing their products (POST for filter body)."""
    permission_classes = [IsApprovedSeller]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = SellerOrderFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_seller_orders(request.user.seller_profile, filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Seller orders fetched.",
            data={
                "results": OrderOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class SellerOrderDetailAPIView(APIView):
    """#S Seller order detail view."""
    permission_classes = [IsApprovedSeller]

    def get(self, request, order_id: int):
        order = get_object_or_404(
            _base_order_queryset().filter(items__seller=request.user.seller_profile).distinct(),
            id=order_id,
        )
        return api_response(data=OrderOutputSerializer(order).data)


class SellerOrderItemStatusAPIView(APIView):
    """#S Seller confirms or marks their order items as PACKED."""
    permission_classes = [IsApprovedSeller]

    def post(self, request, order_id: int):
        order = get_object_or_404(
            Order.objects.filter(items__seller=request.user.seller_profile).distinct(),
            id=order_id,
        )
        serializer = SellerOrderItemStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid status update.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        new_item_status = serializer.validated_data["item_status"]
        order.items.filter(seller=request.user.seller_profile).exclude(
            item_status__in=[OrderItem.ItemStatus.CANCELLED, OrderItem.ItemStatus.DELIVERED]
        ).update(item_status=new_item_status)

        if order.status in {Order.Status.PENDING, Order.Status.CONFIRMED}:
            order.status = Order.Status.PROCESSING
            order.save(update_fields=["status", "updated_at"])
            OrderStatusHistory.objects.create(
                order=order,
                status=Order.Status.PROCESSING,
                note=serializer.validated_data.get("note") or f"Seller updated items to {new_item_status}.",
                changed_by=request.user,
            )

        refreshed = _base_order_queryset().get(id=order.id)
        return api_response(message="Order items updated.", data=OrderOutputSerializer(refreshed).data)


class SellerShipmentCreateAPIView(APIView):
    """#S Seller creates a shipment & tracking AWB for their order items."""
    permission_classes = [IsApprovedSeller]

    def post(self, request, order_id: int):
        order = get_object_or_404(
            Order.objects.filter(items__seller=request.user.seller_profile).distinct(),
            id=order_id,
        )
        serializer = ShipmentCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Shipment validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        shipment = create_seller_shipment(
            order=order,
            seller=request.user.seller_profile,
            validated_data=serializer.validated_data,
            actor=request.user,
        )
        return api_response(
            message="Shipment created and tracking initialized.",
            data=ShipmentOutputSerializer(shipment).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerShipmentTrackingAddAPIView(APIView):
    """#S Seller appends a tracking checkpoint (IN_TRANSIT, OUT_FOR_DELIVERY, DELIVERED)."""
    permission_classes = [IsApprovedSeller]

    def post(self, request, shipment_id: int):
        shipment = get_object_or_404(
            Shipment.objects.select_related("order", "seller"),
            id=shipment_id,
            seller=request.user.seller_profile,
        )
        serializer = ShipmentTrackingAddSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Tracking update validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        event = add_shipment_tracking_event(
            shipment=shipment,
            validated_data=serializer.validated_data,
            actor=request.user,
        )
        return api_response(
            message="Tracking event added.",
            data=ShipmentTrackingOutputSerializer(event).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerReturnFilterListAPIView(APIView):
    """#S Seller filtered list of customer return requests for their products (POST)."""
    permission_classes = [IsApprovedSeller]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = ReturnFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_return_requests(filters, seller=request.user.seller_profile)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Seller return requests fetched.",
            data={
                "results": ReturnRequestOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


# ==============================================================================
# #C CUSTOMER CHECKOUT, ORDER TRACKING, CANCELLATION & RETURNS APIs
# ==============================================================================
class CustomerShippingMethodListAPIView(APIView):
    """#C Simple GET list of active shipping methods for checkout."""
    permission_classes = [AllowAny]

    def get(self, request):
        methods = ShippingMethod.objects.filter(is_active=True)
        return api_response(data=ShippingMethodOutputSerializer(methods, many=True).data)


class CustomerCheckoutAPIView(APIView):
    """#C Atomic checkout from customer's cart into a confirmed/pending order."""
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = CheckoutInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Checkout validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        order = checkout_customer_cart(customer=request.user, validated_data=serializer.validated_data)
        refreshed = _base_order_queryset().get(id=order.id)
        return api_response(
            message="Order placed successfully.",
            data=OrderOutputSerializer(refreshed).data,
            status_code=status.HTTP_201_CREATED,
        )


class CustomerOrderFilterListAPIView(APIView):
    """#C Filtered & paginated customer order history (POST for filter body)."""
    permission_classes = [IsCustomer]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = CustomerOrderFilterSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_customer_orders(request.user, filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Customer orders fetched.",
            data={
                "results": OrderOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class CustomerOrderDetailAPIView(APIView):
    """#C Customer single order detail & shipment tracking timeline."""
    permission_classes = [IsCustomer]

    def get(self, request, order_id: int):
        order = get_object_or_404(_base_order_queryset(), id=order_id, customer=request.user)
        return api_response(data=OrderOutputSerializer(order).data)


class CustomerOrderCancelAPIView(APIView):
    """#C Customer cancels an unshipped order and automatically restores stock."""
    permission_classes = [IsCustomer]

    def post(self, request, order_id: int):
        order = get_object_or_404(_base_order_queryset(), id=order_id, customer=request.user)
        serializer = CustomerOrderCancelSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Cancellation reason required.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        cancelled = cancel_customer_order(
            order=order,
            reason=serializer.validated_data["reason"],
            actor=request.user,
        )
        refreshed = _base_order_queryset().get(id=cancelled.id)
        return api_response(message="Order cancelled and stock restored.", data=OrderOutputSerializer(refreshed).data)


class CustomerReturnCreateAPIView(APIView):
    """#C Customer submits a return request for a delivered item (with optional S3 photo)."""
    permission_classes = [IsCustomer]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, order_id: int):
        order = get_object_or_404(_base_order_queryset(), id=order_id, customer=request.user)
        serializer = CustomerReturnCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Return request validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        ret_req = create_customer_return_request(
            order=order,
            customer=request.user,
            validated_data=serializer.validated_data,
        )
        return api_response(
            message="Return request submitted.",
            data=ReturnRequestOutputSerializer(ret_req).data,
            status_code=status.HTTP_201_CREATED,
        )
