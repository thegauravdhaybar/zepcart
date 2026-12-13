from django.contrib import admin
from payments.models import (
    Invoice,
    PaymentOrder,
    PaymentTransaction,
    PaymentWebhookEvent,
    Refund,
    SellerSubscription,
    SubscriptionPlan,
)

admin.site.register(PaymentOrder)
admin.site.register(PaymentTransaction)
admin.site.register(PaymentWebhookEvent)
admin.site.register(Refund)
admin.site.register(Invoice)
admin.site.register(SubscriptionPlan)
admin.site.register(SellerSubscription)
