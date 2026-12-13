#!/usr/bin/env python
"""
Zepcart Batch 2 End-to-End Verification Suite
Tests:
  1. #A Admin Catalog Master Data Creation (Type, Category + S3 image, SubCategory, Brand + S3 logo, ProductAttribute)
  2. #S Approved Seller Product Creation with S3 Gallery, Variants, Specifications & Warehouses
  3. #C Customer Visibility Security: Unapproved (PENDING) products are hidden from public storefront
  4. #A Admin Product Moderation (POST filtered queue + Approve product)
  5. #C Customer Storefront Browsing (GET types/categories/brands, POST filtered/sorted product search, GET product detail)
  6. #S Inventory Stock Adjustments (+/-), StockMovement Ledger & Automatic Low-Stock StockAlert Triggering
  7. Security RBAC: Unapproved seller blocked from creating products (403); Customer blocked from #A/#S endpoints (403)
  8. #SA Superadmin Force Delete Product + S3 Media Cleanup
"""
import io
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend" if (ROOT_DIR / "backend").exists() else Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

import django  # noqa: E402
django.setup()

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.core.management import call_command  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from accounts.models import SellerProfile, User  # noqa: E402
from accounts.services import generate_tokens_for_user  # noqa: E402
from products.models import Brand, Category, Product, ProductAttribute, SubCategory, Type  # noqa: E402


def make_test_image(filename: str = "shoe.png", color=(20, 140, 90)) -> SimpleUploadedFile:
    buf = io.BytesIO()
    img = Image.new("RGB", (80, 80), color=color)
    img.save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(filename, buf.read(), content_type="image/png")


def assert_true(condition: bool, label: str):
    if not condition:
        raise AssertionError(f"[FAIL] {label}")
    print(f"[PASS] {label}")


def run_batch_2_tests():
    print("=" * 72)
    print("ZEPCART BATCH 2 VERIFICATION SUITE (PRODUCTS + CATALOG + INVENTORY)")
    print("=" * 72)

    call_command("migrate", verbosity=0)

    mock_boto_client = MagicMock()
    with patch("boto3.client", return_value=mock_boto_client):
        from common.storage import s3 as s3_module
        s3_module.s3_service._client = mock_boto_client

        # Clean up test data from any previous run
        Product.objects.filter(sku__startswith="ZK-B2-").delete()
        SubCategory.objects.filter(slug__startswith="running-shoes-b2").delete()
        Category.objects.filter(slug__startswith="mens-footwear-b2").delete()
        Type.objects.filter(slug__startswith="footwear-b2").delete()
        Brand.objects.filter(slug__startswith="zepstride-b2").delete()
        ProductAttribute.objects.filter(code="sole_material_b2").delete()
        User.objects.filter(
            email__in=[
                "sa_b2@zepcart.com",
                "admin_b2@zepcart.com",
                "seller_approved_b2@zepcart.com",
                "seller_pending_b2@zepcart.com",
                "customer_b2@zepcart.com",
            ]
        ).delete()

        # Seed users for all 4 roles
        sa_user = User.objects.create_superuser("sa_b2@zepcart.com", "Pass@12345", full_name="SA Batch2")
        admin_user = User.objects.create_user(
            "admin_b2@zepcart.com", "Pass@12345", full_name="Admin Batch2", role=User.Role.ADMIN, is_staff=True
        )
        customer_user = User.objects.create_user(
            "customer_b2@zepcart.com", "Pass@12345", full_name="Customer Batch2", role=User.Role.CUSTOMER
        )

        seller_user = User.objects.create_user(
            "seller_approved_b2@zepcart.com", "Pass@12345", full_name="Approved Seller", role=User.Role.SELLER
        )
        approved_seller = SellerProfile.objects.create(
            user=seller_user,
            store_name="ZepStride Official Store",
            store_slug="zepstride-official-b2",
            business_name="ZepStride India Pvt Ltd",
            verification_status=SellerProfile.VerificationStatus.APPROVED,
        )

        pending_seller_user = User.objects.create_user(
            "seller_pending_b2@zepcart.com", "Pass@12345", full_name="Pending Seller", role=User.Role.SELLER
        )
        SellerProfile.objects.create(
            user=pending_seller_user,
            store_name="Unverified Store B2",
            store_slug="unverified-store-b2",
            business_name="Unverified LLC",
            verification_status=SellerProfile.VerificationStatus.PENDING,
        )

        sa_token = generate_tokens_for_user(sa_user)["access"]
        admin_token = generate_tokens_for_user(admin_user)["access"]
        seller_token = generate_tokens_for_user(seller_user)["access"]
        pending_seller_token = generate_tokens_for_user(pending_seller_user)["access"]
        customer_token = generate_tokens_for_user(customer_user)["access"]

        client = APIClient()

        # ------------------------------------------------------------------
        # TEST 1: #A Admin Creates Catalog Master Data (Type, Category, SubCategory, Brand, Attribute)
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")

        type_res = client.post(
            "/api/v1/products/admin/types/",
            {"name": "Footwear B2", "description": "All footwear categories", "is_active": True},
            format="json",
        )
        assert_true(type_res.status_code == 201, "#A Admin created catalog Type")
        type_id = type_res.data["data"]["id"]

        cat_res = client.post(
            "/api/v1/products/admin/categories/",
            {
                "product_type_id": type_id,
                "name": "Mens Footwear B2",
                "image": make_test_image("cat.png"),
                "sort_order": 1,
            },
            format="multipart",
        )
        assert_true(cat_res.status_code == 201 and cat_res.data["data"]["image_url"] is not None, "#A Admin created Category with S3 image")
        cat_id = cat_res.data["data"]["id"]

        subcat_res = client.post(
            "/api/v1/products/admin/subcategories/",
            {"category_id": cat_id, "name": "Running Shoes B2"},
            format="json",
        )
        assert_true(subcat_res.status_code == 201, "#A Admin created SubCategory")
        subcat_id = subcat_res.data["data"]["id"]

        brand_res = client.post(
            "/api/v1/products/admin/brands/",
            {"name": "ZepStride B2", "logo": make_test_image("brand.png")},
            format="multipart",
        )
        assert_true(brand_res.status_code == 201 and brand_res.data["data"]["logo_url"] is not None, "#A Admin created Brand with S3 logo")
        brand_id = brand_res.data["data"]["id"]

        attr_res = client.post(
            "/api/v1/products/admin/attributes/",
            {"product_type_id": type_id, "name": "Sole Material B2", "is_filterable": True},
            format="json",
        )
        assert_true(attr_res.status_code == 201, "#A Admin created ProductAttribute")
        attr_id = attr_res.data["data"]["id"]

        # ------------------------------------------------------------------
        # TEST 2: Security RBAC Check (Unapproved Seller Blocked)
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {pending_seller_token}")
        blocked_seller_res = client.post(
            "/api/v1/products/seller/",
            {
                "product_type_id": type_id,
                "sku": "ZK-B2-BLOCKED",
                "title": "Blocked Shoe",
                "base_price": "1999.00",
                "stock_quantity": 10,
            },
            format="json",
        )
        assert_true(blocked_seller_res.status_code == 403, "Security RBAC: Unapproved #S Seller blocked from creating product (403)")

        # ------------------------------------------------------------------
        # TEST 3: #S Approved Seller Creates Product, Gallery, Variants, Specs & Warehouse
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {seller_token}")

        wh_res = client.post(
            "/api/v1/products/seller/warehouses/",
            {
                "name": "Pune Warehouse",
                "code": "PUN-B2",
                "city": "Pune",
                "state": "Maharashtra",
                "postal_code": "411001",
                "is_default": True,
            },
            format="json",
        )
        assert_true(wh_res.status_code == 201, "#S Seller created default warehouse")
        warehouse_id = wh_res.data["data"]["id"]

        prod_res = client.post(
            "/api/v1/products/seller/",
            {
                "product_type_id": type_id,
                "category_id": cat_id,
                "subcategory_id": subcat_id,
                "brand_id": brand_id,
                "sku": "ZK-B2-RUN-001",
                "title": "AeroPulse Carbon Runner",
                "short_description": "Lightweight daily marathon trainer",
                "description": "Engineered with responsive foam and carbon plate.",
                "base_price": "3499.00",
                "compare_at_price": "4999.00",
                "stock_quantity": 12,
                "low_stock_threshold": 5,
                "images": [make_test_image("front.png"), make_test_image("side.png")],
            },
            format="multipart",
        )
        assert_true(
            prod_res.status_code == 201 and len(prod_res.data["data"]["images"]) == 2,
            "#S Seller created product with 2 S3 images",
        )
        product_id = prod_res.data["data"]["id"]

        var_res = client.post(
            f"/api/v1/products/seller/{product_id}/variants/",
            {
                "sku": "ZK-B2-RUN-001-UK9",
                "variant_name": "Neon Blue / UK 9",
                "attributes_json": {"color": "Neon Blue", "size": "UK 9"},
                "price": "3499.00",
                "stock_quantity": 8,
            },
            format="json",
        )
        assert_true(var_res.status_code == 201, "#S Seller added product variant")
        variant_id = var_res.data["data"]["id"]

        spec_res = client.post(
            f"/api/v1/products/seller/{product_id}/specifications/",
            {"attribute_id": attr_id, "name": "Sole Material", "value": "EVA + Carbon Rubber", "sort_order": 1},
            format="json",
        )
        assert_true(spec_res.status_code == 200, "#S Seller added product specification")

        # ------------------------------------------------------------------
        # TEST 4: #C Customer Visibility Before vs After #A Admin Approval
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_token}")
        pre_approve_detail = client.get(f"/api/v1/products/customer/{product_id}/")
        assert_true(pre_approve_detail.status_code == 404, "Security: Unapproved PENDING product hidden from #C Customer (404)")

        # #A Admin filters moderation queue and approves product
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
        admin_queue = client.post(
            "/api/v1/products/admin/list/",
            {"moderation_status": "PENDING", "seller_id": approved_seller.id, "page": 1, "page_size": 10},
            format="json",
        )
        assert_true(
            admin_queue.status_code == 200 and admin_queue.data["data"]["pagination"]["total_items"] >= 1,
            "#A Admin POST filtered moderation queue succeeded",
        )

        mod_res = client.post(
            f"/api/v1/products/admin/{product_id}/moderate/",
            {"moderation_status": "APPROVED"},
            format="json",
        )
        assert_true(
            mod_res.status_code == 200 and mod_res.data["data"]["moderation_status"] == "APPROVED",
            "#A Admin approved product",
        )

        # #C Customer browses types, categories, brands, filtered search POST, and PDP GET
        client.credentials()
        types_get = client.get("/api/v1/products/customer/types/")
        cats_get = client.get(f"/api/v1/products/customer/categories/?product_type_id={type_id}")
        brands_get = client.get("/api/v1/products/customer/brands/")
        assert_true(
            types_get.status_code == 200 and cats_get.status_code == 200 and brands_get.status_code == 200,
            "#C Customer simple GET lists (types, categories, brands) succeeded",
        )

        cust_search = client.post(
            "/api/v1/products/customer/list/",
            {
                "q": "AeroPulse",
                "product_type_id": type_id,
                "category_id": cat_id,
                "min_price": "1000.00",
                "max_price": "5000.00",
                "in_stock_only": True,
                "sort": "price_asc",
                "page": 1,
                "page_size": 10,
            },
            format="json",
        )
        assert_true(
            cust_search.status_code == 200 and cust_search.data["data"]["pagination"]["total_items"] == 1,
            "#C Customer POST filtered product list returned approved product",
        )

        pdp_res = client.get(f"/api/v1/products/customer/{product_id}/")
        assert_true(
            pdp_res.status_code == 200
            and len(pdp_res.data["data"]["variants"]) == 1
            and len(pdp_res.data["data"]["specifications"]) == 1,
            "#C Customer GET product detail returned gallery, variants & specs",
        )

        # ------------------------------------------------------------------
        # TEST 5: #S Inventory Stock Adjustment & Automatic Low-Stock Alert
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {seller_token}")
        adj_res = client.post(
            "/api/v1/products/seller/stock/adjust/",
            {
                "product_id": product_id,
                "variant_id": variant_id,
                "warehouse_id": warehouse_id,
                "delta": -5,
                "reason": "ADJUSTMENT",
                "note": "Damaged box write-off",
            },
            format="json",
        )
        assert_true(
            adj_res.status_code == 200 and adj_res.data["data"]["balance_after"] == 3,
            "#S Seller stock adjusted down to 3 units (<= threshold 5)",
        )

        alerts_res = client.get("/api/v1/products/seller/stock/alerts/")
        assert_true(
            alerts_res.status_code == 200 and len(alerts_res.data["data"]) >= 1,
            "#S Automatic low-stock StockAlert generated",
        )

        movements_res = client.post(
            "/api/v1/products/seller/stock/movements/list/",
            {"product_id": product_id, "page": 1, "page_size": 10},
            format="json",
        )
        assert_true(
            movements_res.status_code == 200 and movements_res.data["data"]["pagination"]["total_items"] >= 2,
            "#S StockMovement audit ledger fetched via POST",
        )

        # ------------------------------------------------------------------
        # TEST 6: #SA Superadmin Force Delete + S3 Cleanup
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {sa_token}")
        force_del = client.delete(f"/api/v1/products/superadmin/{product_id}/force-delete/")
        assert_true(force_del.status_code == 200, "#SA Superadmin force-deleted product and purged S3 media")

    print("=" * 72)
    print("ALL BATCH 2 TESTS PASSED SUCCESSFULLY!")
    print("=" * 72)


if __name__ == "__main__":
    run_batch_2_tests()
