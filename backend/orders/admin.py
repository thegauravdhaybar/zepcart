from django.contrib import admin
from orders.models import (
    Order,
    OrderAddress,
    OrderItem,
    OrderStatusHistory,
    ReturnRequest,
    Shipment,
    ShipmentTracking,
    ShippingMethod,
)

admin.site.register(ShippingMethod)
admin.site.register(Order)
admin.site.register(OrderAddress)
admin.site.register(OrderItem)
admin.site.register(OrderStatusHistory)
admin.site.register(Shipment)
admin.site.register(ShipmentTracking)
admin.site.register(ReturnRequest)
