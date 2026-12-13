from django.urls import path
from products.views import (
    AdminAttributeListCreateAPIView,
    AdminBrandListCreateAPIView,
    AdminCategoryListCreateAPIView,
    AdminProductFilterListAPIView,
    AdminProductModerateAPIView,
    AdminSubCategoryListCreateAPIView,
    AdminTypeListCreateAPIView,
    CustomerBrandListAPIView,
    CustomerCategoryListAPIView,
    CustomerProductDetailAPIView,
    CustomerProductFilterListAPIView,
    CustomerTypeListAPIView,
    SellerProductCreateAPIView,
    SellerProductDetailAPIView,
    SellerProductFilterListAPIView,
    SellerProductImageCreateAPIView,
    SellerProductImageDeleteAPIView,
    SellerProductSpecificationUpsertAPIView,
    SellerProductVariantCreateAPIView,
    SellerProductVariantDetailAPIView,
    SellerStockAdjustAPIView,
    SellerStockAlertListAPIView,
    SellerStockMovementListAPIView,
    SellerWarehouseListCreateAPIView,
    SuperAdminProductForceDeleteAPIView,
)

urlpatterns = [
    # ==================== #SA SUPERADMIN APIs ====================
    path("superadmin/<int:product_id>/force-delete/", SuperAdminProductForceDeleteAPIView.as_view(), name="sa-product-force-delete"),

    # ==================== #A ADMIN APIs ====================
    path("admin/types/", AdminTypeListCreateAPIView.as_view(), name="admin-types"),
    path("admin/categories/", AdminCategoryListCreateAPIView.as_view(), name="admin-categories"),
    path("admin/subcategories/", AdminSubCategoryListCreateAPIView.as_view(), name="admin-subcategories"),
    path("admin/brands/", AdminBrandListCreateAPIView.as_view(), name="admin-brands"),
    path("admin/attributes/", AdminAttributeListCreateAPIView.as_view(), name="admin-attributes"),
    path("admin/list/", AdminProductFilterListAPIView.as_view(), name="admin-products-list"),
    path("admin/<int:product_id>/moderate/", AdminProductModerateAPIView.as_view(), name="admin-product-moderate"),

    # ==================== #S SELLER APIs ====================
    path("seller/", SellerProductCreateAPIView.as_view(), name="seller-product-create"),
    path("seller/list/", SellerProductFilterListAPIView.as_view(), name="seller-products-list"),
    path("seller/<int:product_id>/", SellerProductDetailAPIView.as_view(), name="seller-product-detail"),
    path("seller/<int:product_id>/images/", SellerProductImageCreateAPIView.as_view(), name="seller-product-image-create"),
    path("seller/images/<int:image_id>/", SellerProductImageDeleteAPIView.as_view(), name="seller-product-image-delete"),
    path("seller/<int:product_id>/variants/", SellerProductVariantCreateAPIView.as_view(), name="seller-variant-create"),
    path("seller/variants/<int:variant_id>/", SellerProductVariantDetailAPIView.as_view(), name="seller-variant-detail"),
    path("seller/<int:product_id>/specifications/", SellerProductSpecificationUpsertAPIView.as_view(), name="seller-spec-upsert"),
    path("seller/warehouses/", SellerWarehouseListCreateAPIView.as_view(), name="seller-warehouses"),
    path("seller/stock/adjust/", SellerStockAdjustAPIView.as_view(), name="seller-stock-adjust"),
    path("seller/stock/movements/list/", SellerStockMovementListAPIView.as_view(), name="seller-stock-movements"),
    path("seller/stock/alerts/", SellerStockAlertListAPIView.as_view(), name="seller-stock-alerts"),

    # ==================== #C CUSTOMER APIs ====================
    path("customer/types/", CustomerTypeListAPIView.as_view(), name="customer-types"),
    path("customer/categories/", CustomerCategoryListAPIView.as_view(), name="customer-categories"),
    path("customer/brands/", CustomerBrandListAPIView.as_view(), name="customer-brands"),
    path("customer/list/", CustomerProductFilterListAPIView.as_view(), name="customer-products-list"),
    path("customer/<int:product_id>/", CustomerProductDetailAPIView.as_view(), name="customer-product-detail"),
]
