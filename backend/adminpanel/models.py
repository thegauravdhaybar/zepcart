from decimal import Decimal
from django.conf import settings
from django.db import models


class PlatformCommission(models.Model):
    class Scope(models.TextChoices):
        GLOBAL = "GLOBAL", "Global Default"
        CATEGORY = "CATEGORY", "Category / Type Override"
        SELLER = "SELLER", "Seller Override"

    scope = models.CharField(max_length=20, choices=Scope.choices, default=Scope.GLOBAL, db_index=True)
    product_type_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    seller = models.ForeignKey(
        "accounts.SellerProfile",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="commission_rules",
    )
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10.00"))
    fixed_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    is_active = models.BooleanField(default=True, db_index=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_commissions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "adminpanel_platform_commission"
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.scope} ({self.commission_percent}%)"


class PlatformSettings(models.Model):
    singleton_key = models.CharField(max_length=20, unique=True, default="DEFAULT")
    platform_name = models.CharField(max_length=120, default="Zepcart")
    support_email = models.EmailField(default="support@zepcart.com")
    support_phone = models.CharField(max_length=20, default="+911800123456")
    default_currency = models.CharField(max_length=10, default="INR")
    default_commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10.00"))
    min_payout_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("500.00"))
    auto_approve_sellers = models.BooleanField(default=False)
    auto_approve_products = models.BooleanField(default=False)
    maintenance_mode = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_platform_settings",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "adminpanel_platform_settings"

    @classmethod
    def get_solo(cls) -> "PlatformSettings":
        obj, _ = cls.objects.get_or_create(singleton_key="DEFAULT")
        return obj


class SystemBanner(models.Model):
    class Placement(models.TextChoices):
        HOME_HERO = "HOME_HERO", "Home Hero Carousel"
        CATEGORY_TOP = "CATEGORY_TOP", "Category Header Banner"
        CHECKOUT_PROMO = "CHECKOUT_PROMO", "Checkout Offer Strip"

    title = models.CharField(max_length=180)
    subtitle = models.CharField(max_length=300, blank=True, default="")
    image_s3_key = models.CharField(max_length=512)
    target_url = models.CharField(max_length=500, blank=True, default="")
    placement = models.CharField(max_length=30, choices=Placement.choices, default=Placement.HOME_HERO, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_banners",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "adminpanel_system_banner"
        ordering = ["sort_order", "-created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.placement})"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="audit_logs",
    )
    actor_role = models.CharField(max_length=20, db_index=True)
    action = models.CharField(max_length=100, db_index=True)
    target_model = models.CharField(max_length=100, db_index=True)
    target_id = models.CharField(max_length=64, db_index=True)
    summary = models.CharField(max_length=500, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "adminpanel_audit_log"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.actor_role}] {self.action} -> {self.target_model}#{self.target_id}"
