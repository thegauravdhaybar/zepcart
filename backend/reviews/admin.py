from django.contrib import admin
from reviews.models import DeviceToken, EmailLog, Notification, ProductReview, ReviewImage

admin.site.register(ProductReview)
admin.site.register(ReviewImage)
admin.site.register(Notification)
admin.site.register(DeviceToken)
admin.site.register(EmailLog)
