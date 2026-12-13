from django.contrib import admin
from products.models import (
    Brand,
    Category,
    Product,
    ProductAttribute,
    ProductImage,
    ProductSpecification,
    ProductVariant,
    StockAlert,
    StockMovement,
    SubCategory,
    Type,
    Warehouse,
)

admin.site.register(Type)
admin.site.register(Category)
admin.site.register(SubCategory)
admin.site.register(Brand)
admin.site.register(ProductAttribute)
admin.site.register(Product)
admin.site.register(ProductVariant)
admin.site.register(ProductImage)
admin.site.register(ProductSpecification)
admin.site.register(Warehouse)
admin.site.register(StockMovement)
admin.site.register(StockAlert)
