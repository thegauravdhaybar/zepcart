from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from accounts.models import SellerProfile
from adminpanel.services import record_audit_log
from common.pagination import paginate_queryset
from common.permissions import IsAdminOrSuperAdmin, IsApprovedSeller, IsSuperAdmin
from common.responses import api_response
from common.storage.s3 import s3_service
from common.throttles import SearchListRateThrottle
from products.models import (
    Brand,
    Category,
    Product,
    ProductAttribute,
    ProductImage,
    ProductVariant,
    SubCategory,
    Type,
    Warehouse,
)
from products.selectors import (
    _base_product_queryset,
    filter_admin_products,
    filter_customer_products,
    filter_seller_products,
    filter_seller_stock_movements,
    get_seller_unresolved_alerts,
)
from products.serializers import (
    AdminProductFilterListSerializer,
    AdminProductModerationSerializer,
    BrandCreateSerializer,
    BrandOutputSerializer,
    CategoryCreateSerializer,
    CategoryOutputSerializer,
    CustomerProductFilterListSerializer,
    ProductAttributeCreateSerializer,
    ProductAttributeOutputSerializer,
    ProductCreateSerializer,
    ProductImageOutputSerializer,
    ProductImageUploadSerializer,
    ProductOutputSerializer,
    ProductSpecificationOutputSerializer,
    ProductSpecificationUpsertSerializer,
    ProductUpdateSerializer,
    ProductVariantCreateSerializer,
    ProductVariantOutputSerializer,
    ProductVariantUpdateSerializer,
    SellerProductFilterListSerializer,
    StockAdjustInputSerializer,
    StockAlertOutputSerializer,
    StockMovementFilterInputSerializer,
    StockMovementOutputSerializer,
    SubCategoryCreateSerializer,
    SubCategoryOutputSerializer,
    TypeCreateUpdateSerializer,
    TypeOutputSerializer,
    WarehouseCreateSerializer,
    WarehouseOutputSerializer,
)
from products.services import (
    add_product_image,
    adjust_inventory_stock,
    create_brand,
    create_category,
    create_subcategory,
    create_product_attribute,
    create_product_type,
    create_product_variant,
    create_seller_product,
    create_seller_warehouse,
    upsert_product_specification,
)


# ==============================================================================
# #SA SUPERADMIN CATALOG & PRODUCT OVERRIDE APIs
# ==============================================================================
class SuperAdminProductForceDeleteAPIView(APIView):
    """#SA Superadmin hard-deletes a violating product and purges all S3 media."""
    permission_classes = [IsSuperAdmin]

    def delete(self, request, product_id: int):
        product = get_object_or_404(Product.objects.prefetch_related("images"), id=product_id)
        s3_keys = list(product.images.values_list("s3_key", flat=True))
        title_copy = product.title

        with transaction.atomic():
            product.delete()
            transaction.on_commit(lambda: s3_service.delete_objects(s3_keys))

        record_audit_log(
            request=request,
            action="SUPERADMIN_FORCE_DELETE_PRODUCT",
            target_model="products.Product",
            target_id=product_id,
            summary=f"Force-deleted product '{title_copy}'",
        )
        return api_response(message="Product and S3 media permanently removed.")


# ==============================================================================
# #A ADMIN CATALOG MASTER DATA & PRODUCT MODERATION APIs
# ==============================================================================
class AdminTypeListCreateAPIView(APIView):
    """#A List all product types (GET) or create a product type (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        types = Type.objects.all()
        return api_response(data=TypeOutputSerializer(types, many=True).data)

    def post(self, request):
        serializer = TypeCreateUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Product type validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        obj = create_product_type(validated_data=serializer.validated_data)
        record_audit_log(
            request=request,
            action="CREATE_PRODUCT_TYPE",
            target_model="products.Type",
            target_id=obj.id,
            summary=f"Created product type '{obj.name}'",
        )
        return api_response(
            message="Product type created.",
            data=TypeOutputSerializer(obj).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminCategoryListCreateAPIView(APIView):
    """#A List all categories (GET) or create a category with optional S3 image (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        categories = Category.objects.select_related("product_type").prefetch_related("subcategories").all()
        return api_response(data=CategoryOutputSerializer(categories, many=True).data)

    def post(self, request):
        serializer = CategoryCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Category validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        category = create_category(validated_data=serializer.validated_data, actor_id=request.user.id)
        record_audit_log(
            request=request,
            action="CREATE_CATEGORY",
            target_model="products.Category",
            target_id=category.id,
            summary=f"Created category '{category.name}'",
        )
        return api_response(
            message="Category created.",
            data=CategoryOutputSerializer(category).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminSubCategoryListCreateAPIView(APIView):
    """#A List subcategories (GET) or create a subcategory (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        subs = SubCategory.objects.select_related("category").all()
        return api_response(data=SubCategoryOutputSerializer(subs, many=True).data)

    def post(self, request):
        serializer = SubCategoryCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Subcategory validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        sub = create_subcategory(validated_data=serializer.validated_data)
        return api_response(
            message="Subcategory created.",
            data=SubCategoryOutputSerializer(sub).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminBrandListCreateAPIView(APIView):
    """#A List brands (GET) or create a brand with optional S3 logo (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        brands = Brand.objects.all()
        return api_response(data=BrandOutputSerializer(brands, many=True).data)

    def post(self, request):
        serializer = BrandCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Brand validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        brand = create_brand(validated_data=serializer.validated_data, actor_id=request.user.id)
        return api_response(
            message="Brand created.",
            data=BrandOutputSerializer(brand).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminAttributeListCreateAPIView(APIView):
    """#A List attributes (GET) or create a product attribute (POST)."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        attrs = ProductAttribute.objects.select_related("product_type").all()
        return api_response(data=ProductAttributeOutputSerializer(attrs, many=True).data)

    def post(self, request):
        serializer = ProductAttributeCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Attribute validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        attr = create_product_attribute(validated_data=serializer.validated_data)
        return api_response(
            message="Product attribute created.",
            data=ProductAttributeOutputSerializer(attr).data,
            status_code=status.HTTP_201_CREATED,
        )


class AdminProductFilterListAPIView(APIView):
    """#A Admin filtered product moderation queue (POST for filter payload)."""
    permission_classes = [IsAdminOrSuperAdmin]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = AdminProductFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid product filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_admin_products(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Admin product list fetched.",
            data={
                "results": ProductOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class AdminProductModerateAPIView(APIView):
    """#A Approve, reject, or suspend a seller's product."""
    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request, product_id: int):
        product = get_object_or_404(_base_product_queryset(), id=product_id)
        serializer = AdminProductModerationSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Moderation validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        new_status = serializer.validated_data["moderation_status"]
        note = serializer.validated_data.get("moderation_note", "")

        with transaction.atomic():
            product.moderation_status = new_status
            product.moderation_note = "" if new_status == Product.ModerationStatus.APPROVED else note.strip()
            product.moderated_by = request.user
            if new_status in {Product.ModerationStatus.REJECTED, Product.ModerationStatus.SUSPENDED}:
                product.is_active = False
            product.save(
                update_fields=["moderation_status", "moderation_note", "moderated_by", "is_active", "updated_at"]
            )

        record_audit_log(
            request=request,
            action=f"PRODUCT_{new_status}",
            target_model="products.Product",
            target_id=product.id,
            summary=f"Product '{product.title}' set to {new_status}. {note}".strip(),
        )
        return api_response(
            message=f"Product marked as {new_status}.",
            data=ProductOutputSerializer(product).data,
        )


# ==============================================================================
# #S SELLER PRODUCT, VARIANT, MEDIA & INVENTORY APIs
# ==============================================================================
class SellerProductCreateAPIView(APIView):
    """#S Approved Seller creates a new product with optional S3 images."""
    permission_classes = [IsApprovedSeller]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        serializer = ProductCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Product validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        product = create_seller_product(
            seller=request.user.seller_profile,
            validated_data=serializer.validated_data,
            actor=request.user,
        )
        refreshed = _base_product_queryset().get(id=product.id)
        return api_response(
            message="Product created successfully.",
            data=ProductOutputSerializer(refreshed).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerProductFilterListAPIView(APIView):
    """#S Seller filtered catalog list (POST for filter payload)."""
    permission_classes = [IsApprovedSeller]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = SellerProductFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_seller_products(request.user.seller_profile, filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Seller products fetched.",
            data={
                "results": ProductOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class SellerProductDetailAPIView(APIView):
    """#S Seller retrieves, updates, or deletes their own product (with S3 cleanup)."""
    permission_classes = [IsApprovedSeller]

    def get(self, request, product_id: int):
        product = get_object_or_404(
            _base_product_queryset(),
            id=product_id,
            seller=request.user.seller_profile,
        )
        return api_response(data=ProductOutputSerializer(product).data)

    def patch(self, request, product_id: int):
        product = get_object_or_404(Product, id=product_id, seller=request.user.seller_profile)
        serializer = ProductUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Product update validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        for field, val in serializer.validated_data.items():
            setattr(product, field, val)
        product.save()

        refreshed = _base_product_queryset().get(id=product.id)
        return api_response(message="Product updated.", data=ProductOutputSerializer(refreshed).data)

    def delete(self, request, product_id: int):
        product = get_object_or_404(
            Product.objects.prefetch_related("images"),
            id=product_id,
            seller=request.user.seller_profile,
        )
        s3_keys = list(product.images.values_list("s3_key", flat=True))
        with transaction.atomic():
            product.delete()
            transaction.on_commit(lambda: s3_service.delete_objects(s3_keys))
        return api_response(message="Product and associated S3 images deleted.")


class SellerProductImageCreateAPIView(APIView):
    """#S Upload a single product image to S3."""
    permission_classes = [IsApprovedSeller]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, product_id: int):
        product = get_object_or_404(Product, id=product_id, seller=request.user.seller_profile)
        serializer = ProductImageUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Image validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        img = add_product_image(product=product, validated_data=serializer.validated_data)
        return api_response(
            message="Product image uploaded to S3.",
            data=ProductImageOutputSerializer(img).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerProductImageDeleteAPIView(APIView):
    """#S Delete a product image from MySQL and S3."""
    permission_classes = [IsApprovedSeller]

    def delete(self, request, image_id: int):
        image = get_object_or_404(ProductImage, id=image_id, product__seller=request.user.seller_profile)
        s3_key = image.s3_key
        with transaction.atomic():
            image.delete()
            transaction.on_commit(lambda: s3_service.delete_object(s3_key))
        return api_response(message="Product image deleted.")


class SellerProductVariantCreateAPIView(APIView):
    """#S Add a SKU variant (size/color/pack) to a seller's product."""
    permission_classes = [IsApprovedSeller]

    def post(self, request, product_id: int):
        product = get_object_or_404(Product, id=product_id, seller=request.user.seller_profile)
        serializer = ProductVariantCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Variant validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        variant = create_product_variant(
            product=product,
            validated_data=serializer.validated_data,
            actor=request.user,
        )
        return api_response(
            message="Product variant created.",
            data=ProductVariantOutputSerializer(variant).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerProductVariantDetailAPIView(APIView):
    """#S Update or delete a product variant."""
    permission_classes = [IsApprovedSeller]

    def patch(self, request, variant_id: int):
        variant = get_object_or_404(
            ProductVariant,
            id=variant_id,
            product__seller=request.user.seller_profile,
        )
        serializer = ProductVariantUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Variant update validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        for field, val in serializer.validated_data.items():
            setattr(variant, field, val)
        variant.save()
        return api_response(message="Variant updated.", data=ProductVariantOutputSerializer(variant).data)

    def delete(self, request, variant_id: int):
        variant = get_object_or_404(
            ProductVariant,
            id=variant_id,
            product__seller=request.user.seller_profile,
        )
        variant.delete()
        return api_response(message="Variant deleted.")


class SellerProductSpecificationUpsertAPIView(APIView):
    """#S Add or update technical specifications for a product."""
    permission_classes = [IsApprovedSeller]

    def post(self, request, product_id: int):
        product = get_object_or_404(Product, id=product_id, seller=request.user.seller_profile)
        serializer = ProductSpecificationUpsertSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Specification validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        spec = upsert_product_specification(product=product, validated_data=serializer.validated_data)
        return api_response(
            message="Specification saved.",
            data=ProductSpecificationOutputSerializer(spec).data,
        )


class SellerWarehouseListCreateAPIView(APIView):
    """#S List seller warehouses (GET) or create a warehouse (POST)."""
    permission_classes = [IsApprovedSeller]

    def get(self, request):
        warehouses = Warehouse.objects.filter(seller=request.user.seller_profile)
        return api_response(data=WarehouseOutputSerializer(warehouses, many=True).data)

    def post(self, request):
        serializer = WarehouseCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Warehouse validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        wh = create_seller_warehouse(seller=request.user.seller_profile, validated_data=serializer.validated_data)
        return api_response(
            message="Warehouse created.",
            data=WarehouseOutputSerializer(wh).data,
            status_code=status.HTTP_201_CREATED,
        )


class SellerStockAdjustAPIView(APIView):
    """#S Adjust inventory stock (+/-) with ledger audit trail and low-stock alert checks."""
    permission_classes = [IsApprovedSeller]

    def post(self, request):
        serializer = StockAdjustInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Stock adjustment validation failed.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        movement = adjust_inventory_stock(
            seller=request.user.seller_profile,
            validated_data=serializer.validated_data,
            actor=request.user,
        )
        return api_response(
            message="Stock adjusted successfully.",
            data=StockMovementOutputSerializer(movement).data,
        )


class SellerStockMovementListAPIView(APIView):
    """#S Filtered stock ledger movements (POST for filter payload)."""
    permission_classes = [IsApprovedSeller]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = StockMovementFilterInputSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid stock movement filters.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_seller_stock_movements(request.user.seller_profile, filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Stock movements fetched.",
            data={
                "results": StockMovementOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class SellerStockAlertListAPIView(APIView):
    """#S Active low-stock alerts for the seller."""
    permission_classes = [IsApprovedSeller]

    def get(self, request):
        alerts = get_seller_unresolved_alerts(request.user.seller_profile)
        return api_response(data=StockAlertOutputSerializer(alerts, many=True).data)


# ==============================================================================
# #C CUSTOMER / PUBLIC STOREFRONT CATALOG & PRODUCT BROWSING APIs
# ==============================================================================
class CustomerTypeListAPIView(APIView):
    """#C Simple GET list of active product types (catalog root)."""
    permission_classes = [AllowAny]

    def get(self, request):
        types = Type.objects.filter(is_active=True)
        return api_response(data=TypeOutputSerializer(types, many=True).data)


class CustomerCategoryListAPIView(APIView):
    """#C Simple GET list of active categories with nested subcategories."""
    permission_classes = [AllowAny]

    def get(self, request):
        qs = Category.objects.select_related("product_type").prefetch_related("subcategories").filter(is_active=True)
        type_id = request.query_params.get("product_type_id")
        if type_id and type_id.isdigit():
            qs = qs.filter(product_type_id=int(type_id))
        return api_response(data=CategoryOutputSerializer(qs, many=True).data)


class CustomerBrandListAPIView(APIView):
    """#C Simple GET list of active brands."""
    permission_classes = [AllowAny]

    def get(self, request):
        brands = Brand.objects.filter(is_active=True)
        return api_response(data=BrandOutputSerializer(brands, many=True).data)


class CustomerProductFilterListAPIView(APIView):
    """#C Filtered, searched, sorted & paginated storefront products (POST for filter body)."""
    permission_classes = [AllowAny]
    throttle_classes = [SearchListRateThrottle]

    def post(self, request):
        serializer = CustomerProductFilterListSerializer(data=request.data)
        if not serializer.is_valid():
            return api_response(
                success=False,
                message="Invalid storefront filter payload.",
                errors=serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        filters = serializer.validated_data
        qs = filter_customer_products(filters)
        paged = paginate_queryset(qs, page=filters["page"], page_size=filters["page_size"])
        return api_response(
            message="Storefront products retrieved.",
            data={
                "results": ProductOutputSerializer(paged["items"], many=True).data,
                "pagination": paged["meta"],
            },
        )


class CustomerProductDetailAPIView(APIView):
    """#C Public/Customer single product detail page API."""
    permission_classes = [AllowAny]

    def get(self, request, product_id: int):
        product = get_object_or_404(
            _base_product_queryset(),
            id=product_id,
            is_active=True,
            moderation_status=Product.ModerationStatus.APPROVED,
            seller__verification_status=SellerProfile.VerificationStatus.APPROVED,
        )
        return api_response(data=ProductOutputSerializer(product).data)
