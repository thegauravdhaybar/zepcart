from django.contrib import admin
from accounts.models import Address, CustomerProfile, OTPChallenge, SellerDocument, SellerProfile, User

admin.site.register(User)
admin.site.register(CustomerProfile)
admin.site.register(SellerProfile)
admin.site.register(SellerDocument)
admin.site.register(OTPChallenge)
admin.site.register(Address)
