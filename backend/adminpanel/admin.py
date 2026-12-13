from django.contrib import admin
from adminpanel.models import AuditLog, PlatformCommission, PlatformSettings, SystemBanner

admin.site.register(PlatformCommission)
admin.site.register(PlatformSettings)
admin.site.register(SystemBanner)
admin.site.register(AuditLog)
