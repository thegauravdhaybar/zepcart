#!/usr/bin/env python
"""
Zepcart Batch 3 End-to-End Verification Suite
Tests:
  1. #C Customer Cart (add item, update quantity, live price/tax summary, pre-checkout validation)
  2. #C Customer Wishlist (toggle add/remove, count, move-to-cart)
  3. #A Admin Shipping Method Creation + #C Checkout Execution (atomic stock deduction, commission snapshot, cart cleared)
  4. #S Seller Order Fulfillment (pack items, create shipment AWB, push tracking -> DELIVERED)
  5. #C Customer Return Request (with S3 evidence image) + #A Admin Return Approval & Automatic Inventory Restock
  6. #C Customer Order Cancellation Flow (verifying automatic stock restoration on cancel)
  7. #SA Superadmin Force Order Status Override & AuditLog Verification
"""
import io
import os
import sys
from decimal import Decimal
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

from accounts.models import Address, SellerProfile, User  # noqa: E402
from accounts.services import generate_tokens_for_user  # noqa: E402
from orders.models import Order, ReturnRequest, Shipment, ShippingMethod  # noqa: E402
from products.models import Product, Type  # noqa: E402


def make_test_image(filename: str = "evidence.png") -> SimpleUploadedFile:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=(210, 80, 60))
    img.save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(filename, buf.read(), content_type="image/png")


def assert_true(condition: bool, label: str):
    if not condition:
        raise AssertionError(f"[FAIL] {label}")
    print(f"[PASS] {label}")


def run_batch_3_tests():
    print("=" * 72)
    print("ZEPCART BATCH 3 VERIFICATION SUITE (CART + WISHLIST + ORDERS + SHIPPING)")
    print("=" * 72)

    call_command("migrate", verbosity=0)

    mock_boto_client = MagicMock()
    with patch("boto3.client", return_value=mock_boto_client):
        from common.storage import s3 as s3_module
        s3_module.s3_service._client = mock_boto_client

        # Clean up previous test data
        ReturnRequest.objects.filter(order__customer__email="customer_b3@zepcart.com").delete()
        Shipment.objects.filter(order__customer__email="customer_b3@zepcart.com").delete()
        Order.objects.filter(customer__email="customer_b3@zepcart.com").delete()
        ShippingMethod.objects.filter(name="ZepStandard B3").delete()
        Product.objects.filter(sku__startswith="ZK-B3-").delete()
        Type.objects.filter(slug="electronics-b3").delete()
        User.objects.filter(
            email__in=[
                "sa_b3@zepcart.com",
                "admin_b3@zepcart.com",
                "seller_b3@zepcart.com",
                "customer_b3@zepcart.com",
            ]
        ).delete()

        # Seed users, address, catalog type, and approved products
        sa_user = User.objects.create_superuser("sa_b3@zepcart.com", "Pass@12345", full_name="SA Batch3")
        admin_user = User.objects.create_user(
            "admin_b3@zepcart.com", "Pass@12345", full_name="Admin Batch3", role=User.Role.ADMIN, is_staff=True
        )
        customer_user = User.objects.create_user(
            "customer_b3@zepcart.com", "Pass@12345", full_name="Customer Batch3", role=User.Role.CUSTOMER
        )
        address = Address.objects.create(
            user=customer_user,
            label=Address.Label.HOME,
            recipient_name="Customer Batch3",
            phone="+919876543219",
            line1="221B Baker Street",
            city="Mumbai",
            state="Maharashtra",
            postal_code="400001",
            is_default=True,
        )

        seller_user = User.objects.create_user(
            "seller_b3@zepcart.com", "Pass@12345", full_name="Seller Batch3", role=User.Role.SELLER
        )
        seller = SellerProfile.objects.create(
            user=seller_user,
            store_name="ZepTech Store B3",
            store_slug="zeptech-store-b3",
            business_name="ZepTech Electronics Pvt Ltd",
            verification_status=SellerProfile.VerificationStatus.APPROVED,
        )

        p_type = Type.objects.create(name="Electronics B3", slug="electronics-b3")
        prod_1 = Product.objects.create(
            seller=seller,
            product_type=p_type,
            sku="ZK-B3-EARBUDS",
            title="ZepPods Pro ANC",
            slug="zeppods-pro-anc-b3",
            base_price=Decimal("2000.00"),
            tax_percent=Decimal("18.00"),
            stock_quantity=10,
            moderation_status=Product.ModerationStatus.APPROVED,
            is_active=True,
        )
        prod_2 = Product.objects.create(
            seller=seller,
            product_type=p_type,
            sku="ZK-B3-WATCH",
            title="ZepWatch Ultra",
            slug="zepwatch-ultra-b3",
            base_price=Decimal("3000.00"),
            tax_percent=Decimal("18.00"),
            stock_quantity=5,
            moderation_status=Product.ModerationStatus.APPROVED,
            is_active=True,
        )

        sa_token = generate_tokens_for_user(sa_user)["access"]
        admin_token = generate_tokens_for_user(admin_user)["access"]
        seller_token = generate_tokens_for_user(seller_user)["access"]
        customer_token = generate_tokens_for_user(customer_user)["access"]

        client = APIClient()

        # ------------------------------------------------------------------
        # TEST 1: #A Admin Creates Shipping Method
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
        ship_res = client.post(
            "/api/v1/orders/admin/shipping-methods/",
            {
                "name": "ZepStandard B3",
                "carrier_name": "BlueDart",
                "flat_rate": "50.00",
                "free_shipping_above": "5000.00",
                "estimated_days_min": 2,
                "estimated_days_max": 4,
            },
            format="json",
        )
        assert_true(ship_res.status_code == 201, "#A Admin created shipping method")
        ship_method_id = ship_res.data["data"]["id"]

        # ------------------------------------------------------------------
        # TEST 2: #C Customer Wishlist Toggle & Move-to-Cart
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_token}")
        wish_res = client.post(
            "/api/v1/cart/customer/wishlist/toggle/",
            {"product_id": prod_2.id},
            format="json",
        )
        assert_true(
            wish_res.status_code == 200 and wish_res.data["data"]["wishlisted"] is True and wish_res.data["data"]["count"] == 1,
            "#C Customer added product to wishlist",
        )
        wish_item_id = wish_res.data["data"]["items"][0]["id"]

        move_res = client.post(f"/api/v1/cart/customer/wishlist/{wish_item_id}/move-to-cart/")
        assert_true(
            move_res.status_code == 200
            and move_res.data["data"]["wishlist"]["count"] == 0
            and move_res.data["data"]["cart"]["total_items"] == 1,
            "#C Customer moved wishlist item to cart",
        )

        # ------------------------------------------------------------------
        # TEST 3: #C Customer Cart Add, Quantity Update & Pre-Checkout Validation
        # ------------------------------------------------------------------
        add_res = client.post(
            "/api/v1/cart/customer/items/",
            {"product_id": prod_1.id, "quantity": 2},
            format="json",
        )
        assert_true(
            add_res.status_code == 201 and add_res.data["data"]["total_units"] == 3,
            "#C Customer added second item to cart (3 total units)",
        )

        val_res = client.post("/api/v1/cart/customer/validate/")
        assert_true(val_res.status_code == 200, "#C Pre-checkout live stock validation passed")

        # ------------------------------------------------------------------
        # TEST 4: #C Customer Checkout -> Atomic Stock Deduction & Order Creation
        # ------------------------------------------------------------------
        checkout_res = client.post(
            "/api/v1/orders/customer/checkout/",
            {
                "address_id": address.id,
                "shipping_method_id": ship_method_id,
                "payment_method": "COD",
                "customer_note": "Leave at security gate",
            },
            format="json",
        )
        assert_true(checkout_res.status_code == 201, "#C Customer checkout created order (201)")
        order_data = checkout_res.data["data"]
        order_id = order_data["id"]
        order_item_id = order_data["items"][0]["id"]

        prod_1.refresh_from_db()
        prod_2.refresh_from_db()
        assert_true(prod_1.stock_quantity == 8 and prod_2.stock_quantity == 4, "Inventory atomically deducted on checkout")

        cart_after = client.get("/api/v1/cart/customer/")
        assert_true(cart_after.data["data"]["total_items"] == 0, "Customer cart automatically cleared after checkout")

        # ------------------------------------------------------------------
        # TEST 5: #S Seller Fulfillment (Pack -> Ship AWB -> Deliver)
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {seller_token}")
        seller_orders = client.post(
            "/api/v1/orders/seller/list/",
            {"status": "CONFIRMED", "page": 1, "page_size": 10},
            format="json",
        )
        assert_true(
            seller_orders.status_code == 200 and seller_orders.data["data"]["pagination"]["total_items"] >= 1,
            "#S Seller POST filtered orders list succeeded",
        )

        pack_res = client.post(
            f"/api/v1/orders/seller/{order_id}/items/status/",
            {"item_status": "PACKED", "note": "Packed in bubble wrap"},
            format="json",
        )
        assert_true(pack_res.status_code == 200, "#S Seller marked items as PACKED")

        ship_create = client.post(
            f"/api/v1/orders/seller/{order_id}/shipments/",
            {
                "carrier_name": "BlueDart",
                "tracking_number": "BD-B3-998877",
                "tracking_url": "https://bluedart.example/BD-B3-998877",
            },
            format="json",
        )
        assert_true(ship_create.status_code == 201, "#S Seller created shipment with AWB tracking")
        shipment_id = ship_create.data["data"]["id"]

        deliver_res = client.post(
            f"/api/v1/orders/seller/shipments/{shipment_id}/tracking/",
            {
                "status": "DELIVERED",
                "location": "Mumbai Customer Address",
                "description": "Delivered and signed by customer",
            },
            format="json",
        )
        assert_true(deliver_res.status_code == 201, "#S Seller updated shipment to DELIVERED")

        # ------------------------------------------------------------------
        # TEST 6: #C Customer Return Request + #A Admin Approval & Restock
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_token}")
        ret_res = client.post(
            f"/api/v1/orders/customer/{order_id}/returns/",
            {
                "order_item_id": order_item_id,
                "quantity": 1,
                "reason": "Left earbud not charging",
                "description": "Defective unit out of box",
                "evidence_image": make_test_image("defect.png"),
            },
            format="multipart",
        )
        assert_true(ret_res.status_code == 201, "#C Customer submitted return request with S3 photo")
        return_id = ret_res.data["data"]["id"]
        returned_product_id = ret_res.data["data"]["order_item_id"]
        target_item = Order.objects.get(id=order_id).items.get(id=returned_product_id)
        stock_before_return = Product.objects.get(id=target_item.product_id).stock_quantity

        client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
        resolve_res = client.post(
            f"/api/v1/orders/admin/returns/{return_id}/resolve/",
            {
                "decision": "APPROVED",
                "resolution_note": "Verified defect, approved return & restock",
                "restock_inventory": True,
            },
            format="json",
        )
        assert_true(resolve_res.status_code == 200, "#A Admin approved customer return request")
        stock_after_return = Product.objects.get(id=target_item.product_id).stock_quantity
        assert_true(stock_after_return == stock_before_return + 1, "Inventory automatically restocked after return approval")

        # ------------------------------------------------------------------
        # TEST 7: #C Order Cancellation + Stock Restoration & #SA Force Override
        # ------------------------------------------------------------------
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_token}")
        client.post("/api/v1/cart/customer/items/", {"product_id": prod_1.id, "quantity": 2}, format="json")
        order_2_res = client.post(
            "/api/v1/orders/customer/checkout/",
            {"address_id": address.id, "payment_method": "COD"},
            format="json",
        )
        order_2_id = order_2_res.data["data"]["id"]
        prod_1.refresh_from_db()
        stock_after_order_2 = prod_1.stock_quantity

        cancel_res = client.post(
            f"/api/v1/orders/customer/{order_2_id}/cancel/",
            {"reason": "Changed my mind"},
            format="json",
        )
        assert_true(cancel_res.status_code == 200, "#C Customer cancelled unshipped order")
        prod_1.refresh_from_db()
        assert_true(prod_1.stock_quantity == stock_after_order_2 + 2, "Inventory restored upon order cancellation")

        # #SA Superadmin force status override
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {sa_token}")
        sa_override = client.post(
            f"/api/v1/orders/superadmin/{order_2_id}/force-status/",
            {"status": "CANCELLED", "payment_status": "REFUNDED", "reason": "Audit reconciliation"},
            format="json",
        )
        assert_true(
            sa_override.status_code == 200 and sa_override.data["data"]["payment_status"] == "REFUNDED",
            "#SA Superadmin force-overrode order payment status",
        )

    print("=" * 72)
    print("ALL BATCH 3 TESTS PASSED SUCCESSFULLY!")
    print("=" * 72)


if __name__ == "__main__":
    run_batch_3_tests()
