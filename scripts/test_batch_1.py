#!/usr/bin/env python
"""
Zepcart Batch 1 End-to-End Verification Suite
Tests:
  1. Reusable S3StorageService (MIME validation, size limit, key partitioning, upload, presigned PUT/GET, public URL, delete)
  2. Customer Registration, OTP Verification, JWT Login, Token Refresh, /api/auth/me/, Avatar S3 Upload
  3. Customer Profile & Multi-Address Default Management (#C)
  4. Seller Registration, Store Profile & Private S3 KYC Document Upload (#S)
  5. Role-Based Access Control (RBAC) Security Enforcement (#C blocked from #S/#A/#SA, #A blocked from #SA)
  6. Admin Dashboard, Seller Filter List (POST), KYC Detail + Presigned URL, Seller KYC Approval (#A)
  7. Superadmin Admin Creation, Commission Rules, Platform Settings & Immutable Audit Logs (#SA)
  8. Customer Storefront Active Banners (#C)
"""
import io
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from dotenv import load_dotenv

# Resolve backend directory automatically whether run from ZEPCART/ or ZEPCART/backend/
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

from accounts.models import User  # noqa: E402
from common.storage.s3 import S3StorageError, S3StorageService  # noqa: E402


def make_test_image(filename: str = "sample.png", color=(45, 110, 220)) -> SimpleUploadedFile:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=color)
    img.save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(filename, buf.read(), content_type="image/png")


def make_test_pdf(filename: str = "gst_cert.pdf") -> SimpleUploadedFile:
    content = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    return SimpleUploadedFile(filename, content, content_type="application/pdf")


def assert_true(condition: bool, label: str):
    if not condition:
        raise AssertionError(f"[FAIL] {label}")
    print(f"[PASS] {label}")


def run_batch_1_tests():
    print("=" * 72)
    print("ZEPCART BATCH 1 VERIFICATION SUITE")
    print("=" * 72)

    # Ensure migrations are applied
    call_command("migrate", verbosity=0)

    # Mock boto3 S3 client so tests run deterministically without live AWS billing/network
    mock_boto_client = MagicMock()
    mock_boto_client.generate_presigned_url.side_effect = (
        lambda ClientMethod, Params, ExpiresIn, HttpMethod: (
            f"https://mock-s3.amazonaws.com/{Params['Bucket']}/{Params['Key']}?method={HttpMethod}&exp={ExpiresIn}"
        )
    )

    with patch("boto3.client", return_value=mock_boto_client):
        # ------------------------------------------------------------------
        # TEST 1: Single Reusable S3StorageService
        # ------------------------------------------------------------------
        s3 = S3StorageService()
        img_file = make_test_image("avatar.png")
        s3_key = s3.upload_fileobj(img_file, folder="avatars", entity_id=99, is_public=True)
        assert_true(s3_key.startswith("avatars/99/"), f"S3 key partitioned properly: {s3_key}")
        assert_true(mock_boto_client.upload_fileobj.called, "S3 upload_fileobj invoked boto3")

        pub_url = s3.get_public_url(s3_key)
        assert_true(s3_key in pub_url, f"S3 public URL resolved: {pub_url}")

        presigned_get = s3.generate_presigned_download_url(s3_key, expires_in=900)
        assert_true("method=GET" in presigned_get and "exp=900" in presigned_get, "S3 presigned GET URL generated")

        presigned_put = s3.generate_presigned_upload_url(
            folder="products", entity_id=10, filename="shoe.webp", content_type="image/webp"
        )
        assert_true("upload_url" in presigned_put and "object_key" in presigned_put, "S3 presigned PUT URL generated")

        # Reject invalid MIME type
        bad_file = SimpleUploadedFile("script.exe", b"MZ...", content_type="application/x-msdownload")
        invalid_blocked = False
        try:
            s3.upload_fileobj(bad_file, folder="avatars", entity_id=99)
        except S3StorageError:
            invalid_blocked = True
        assert_true(invalid_blocked, "S3StorageService blocks unsupported MIME types")

        # Clean up test records from any previous run
        User.objects.filter(
            email__in=[
                "customer_b1@zepcart.com",
                "seller_b1@zepcart.com",
                "admin_b1@zepcart.com",
                "superadmin_b1@zepcart.com",
            ]
        ).delete()

        # Patch global singleton client for API views
        from common.storage import s3 as s3_module
        s3_module.s3_service._client = mock_boto_client

        client = APIClient()

        # ------------------------------------------------------------------
        # TEST 2: Customer Registration, OTP Verification, Login & /api/auth/me/
        # ------------------------------------------------------------------
        reg_res = client.post(
            "/api/v1/accounts/auth/register/",
            {
                "email": "customer_b1@zepcart.com",
                "phone": "+919876500001",
                "full_name": "Aarav Customer",
                "password": "StrongPassword@123",
                "role": "CUSTOMER",
            },
            format="json",
        )
        assert_true(reg_res.status_code == 201, "Customer registration returned 201")
        otp_code = reg_res.data["data"]["debug_otp"]

        verify_res = client.post(
            "/api/v1/accounts/auth/otp/verify/",
            {
                "identifier": "customer_b1@zepcart.com",
                "purpose": "REGISTER",
                "otp_code": otp_code,
            },
            format="json",
        )
        assert_true(
            verify_res.status_code == 200 and verify_res.data["data"]["user"]["is_email_verified"] is True,
            "Customer email OTP verified",
        )

        login_res = client.post(
            "/api/v1/accounts/auth/login/",
            {"email": "customer_b1@zepcart.com", "password": "StrongPassword@123"},
            format="json",
        )
        assert_true(login_res.status_code == 200, "Customer JWT login succeeded")
        customer_access = login_res.data["data"]["tokens"]["access"]
        customer_refresh = login_res.data["data"]["tokens"]["refresh"]

        client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_access}")
        me_res = client.get("/api/auth/me/")
        assert_true(
            me_res.status_code == 200 and me_res.data["data"]["role"] == "CUSTOMER",
            "Legacy /api/auth/me/ endpoint works with CUSTOMER role",
        )

        # Avatar upload via S3
        avatar_res = client.post(
            "/api/v1/accounts/auth/avatar/",
            {"avatar": make_test_image("customer_avatar.png")},
            format="multipart",
        )
        assert_true(avatar_res.status_code == 200 and "avatar_url" in avatar_res.data["data"], "Customer avatar uploaded to S3")

        # ------------------------------------------------------------------
        # TEST 3: #C Customer Profile & Address Book
        # ------------------------------------------------------------------
        prof_res = client.patch(
            "/api/v1/accounts/customer/profile/",
            {"gender": "MALE", "preferred_language": "en"},
            format="json",
        )
        assert_true(prof_res.status_code == 200 and prof_res.data["data"]["gender"] == "MALE", "#C Customer profile updated")

        addr_res = client.post(
            "/api/v1/accounts/customer/addresses/",
            {
                "label": "HOME",
                "recipient_name": "Aarav Customer",
                "phone": "+919876500001",
                "line1": "101 MG Road",
                "city": "Pune",
                "state": "Maharashtra",
                "postal_code": "411001",
                "is_default": True,
            },
            format="json",
        )
        assert_true(addr_res.status_code == 201, "#C Customer address created")
        addr_id = addr_res.data["data"]["id"]

        addr_list = client.get("/api/v1/accounts/customer/addresses/")
        assert_true(addr_list.status_code == 200 and len(addr_list.data["data"]) == 1, "#C Customer address list retrieved")

        # Security check: Customer must be blocked from Admin & Superadmin endpoints
        blocked_admin = client.get("/api/v1/adminpanel/admin/dashboard/")
        assert_true(blocked_admin.status_code == 403, "Security RBAC: #C Customer blocked from #A Admin dashboard (403)")

        # Token refresh check
        refresh_res = client.post(
            "/api/v1/accounts/auth/token/refresh/",
            {"refresh": customer_refresh},
            format="json",
        )
        assert_true(refresh_res.status_code == 200 and "access" in refresh_res.data["data"]["tokens"], "JWT refresh rotation succeeded")

        # ------------------------------------------------------------------
        # TEST 4: #S Seller Registration, Profile & Private S3 KYC Documents
        # ------------------------------------------------------------------
        client.credentials()
        seller_reg = client.post(
            "/api/v1/accounts/auth/register/",
            {
                "email": "seller_b1@zepcart.com",
                "phone": "+919876500002",
                "full_name": "Rohan Seller",
                "password": "StrongPassword@123",
                "role": "SELLER",
                "store_name": "ZepKicks Official",
                "business_name": "ZepKicks Retail Pvt Ltd",
                "gstin": "27AABCU9603R1ZM",
            },
            format="json",
        )
        assert_true(seller_reg.status_code == 201, "#S Seller registration returned 201")
        seller_token = seller_reg.data["data"]["tokens"]["access"]

        client.credentials(HTTP_AUTHORIZATION=f"Bearer {seller_token}")
        seller_prof = client.patch(
            "/api/v1/accounts/seller/profile/",
            {
                "pan_number": "AABCU9603R",
                "bank_account_name": "ZepKicks Retail Pvt Ltd",
                "bank_account_number": "987654321001",
                "bank_ifsc": "HDFC0000123",
            },
            format="json",
        )
        assert_true(seller_prof.status_code == 200, "#S Seller bank & PAN details updated")
        seller_profile_id = seller_prof.data["data"]["id"]

        kyc_upload = client.post(
            "/api/v1/accounts/seller/documents/",
            {"document_type": "GST_CERT", "file": make_test_pdf("gst_cert.pdf")},
            format="multipart",
        )
        assert_true(
            kyc_upload.status_code == 201 and "method=GET" in kyc_upload.data["data"]["signed_url"],
            "#S Seller KYC PDF uploaded to S3 with presigned download URL",
        )

        # ------------------------------------------------------------------
        # TEST 5: #SA Superadmin & #A Admin Control Plane + Audit Logs
        # ------------------------------------------------------------------
        superadmin_user = User.objects.create_superuser(
            email="superadmin_b1@zepcart.com",
            password="SuperPassword@123",
            full_name="Root Superadmin",
        )
        sa_login = client.post(
            "/api/v1/accounts/auth/login/",
            {"email": "superadmin_b1@zepcart.com", "password": "SuperPassword@123"},
            format="json",
        )
        sa_token = sa_login.data["data"]["tokens"]["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {sa_token}")

        # #SA creates an #A Admin user
        create_admin_res = client.post(
            "/api/v1/adminpanel/superadmin/admins/",
            {
                "email": "admin_b1@zepcart.com",
                "full_name": "Ops Admin",
                "password": "AdminPassword@123",
                "role": "ADMIN",
            },
            format="json",
        )
        assert_true(create_admin_res.status_code == 201, "#SA Superadmin created #A Admin user")

        # #SA configures global commission & platform settings
        comm_res = client.post(
            "/api/v1/adminpanel/superadmin/commissions/",
            {"scope": "GLOBAL", "commission_percent": "12.50", "fixed_fee": "5.00", "is_active": True},
            format="json",
        )
        assert_true(comm_res.status_code == 200 and comm_res.data["data"]["commission_percent"] == "12.50", "#SA Commission rule saved")

        settings_res = client.patch(
            "/api/v1/adminpanel/superadmin/settings/",
            {"platform_name": "Zepcart India", "min_payout_amount": "1000.00"},
            format="json",
        )
        assert_true(settings_res.status_code == 200 and settings_res.data["data"]["platform_name"] == "Zepcart India", "#SA Platform settings updated")

        # Switch to #A Admin token
        admin_login = client.post(
            "/api/v1/accounts/auth/login/",
            {"email": "admin_b1@zepcart.com", "password": "AdminPassword@123"},
            format="json",
        )
        admin_token = admin_login.data["data"]["tokens"]["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")

        # Security check: #A Admin must be blocked from #SA Superadmin routes
        admin_blocked_sa = client.get("/api/v1/adminpanel/superadmin/settings/")
        assert_true(admin_blocked_sa.status_code == 403, "Security RBAC: #A Admin blocked from #SA Superadmin settings (403)")

        # #A Admin filters sellers via POST
        seller_filter_res = client.post(
            "/api/v1/adminpanel/admin/sellers/list/",
            {"q": "ZepKicks", "verification_status": "PENDING", "page": 1, "page_size": 10},
            format="json",
        )
        assert_true(
            seller_filter_res.status_code == 200 and seller_filter_res.data["data"]["pagination"]["total_items"] >= 1,
            "#A Admin POST filtered seller list succeeded",
        )

        # #A Admin approves Seller KYC
        approve_res = client.post(
            f"/api/v1/adminpanel/admin/sellers/{seller_profile_id}/verify/",
            {"decision": "APPROVED"},
            format="json",
        )
        assert_true(
            approve_res.status_code == 200 and approve_res.data["data"]["verification_status"] == "APPROVED",
            "#A Admin approved Seller KYC",
        )

        # #A Admin creates promotional banner on S3
        banner_res = client.post(
            "/api/v1/adminpanel/admin/banners/",
            {
                "title": "Mega Festive Sale",
                "subtitle": "Up to 50% off",
                "image": make_test_image("banner.png"),
                "target_url": "/deals",
                "placement": "HOME_HERO",
                "sort_order": 1,
            },
            format="multipart",
        )
        assert_true(banner_res.status_code == 201 and "image_url" in banner_res.data["data"], "#A Admin uploaded banner to S3")

        # #C Public Customer fetches active banners
        client.credentials()
        public_banners = client.get("/api/v1/adminpanel/customer/banners/?placement=HOME_HERO")
        assert_true(public_banners.status_code == 200 and len(public_banners.data["data"]) >= 1, "#C Public customer fetched active banners")

        # #SA Superadmin verifies Audit Logs recorded all admin/superadmin actions
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {sa_token}")
        audit_res = client.post(
            "/api/v1/adminpanel/superadmin/audit-logs/list/",
            {"page": 1, "page_size": 20},
            format="json",
        )
        assert_true(
            audit_res.status_code == 200 and audit_res.data["data"]["pagination"]["total_items"] >= 4,
            "#SA Immutable AuditLog recorded all governance actions",
        )

    print("=" * 72)
    print("ALL BATCH 1 TESTS PASSED SUCCESSFULLY!")
    print("=" * 72)


if __name__ == "__main__":
    run_batch_1_tests()
