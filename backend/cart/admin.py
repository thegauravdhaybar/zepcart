from django.contrib import admin
from cart.models import Cart, CartItem, Wishlist, WishlistItem

admin.site.register(Cart)
admin.site.register(CartItem)
admin.site.register(Wishlist)
admin.site.register(WishlistItem)
