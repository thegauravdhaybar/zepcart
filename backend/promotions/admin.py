from django.contrib import admin
from promotions.models import Coupon, CouponUsage, FlashDeal

admin.site.register(Coupon)
admin.site.register(CouponUsage)
admin.site.register(FlashDeal)
