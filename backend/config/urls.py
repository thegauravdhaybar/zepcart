from django.urls import include, path
from accounts.views import MeAPIView

urlpatterns = [
    # Legacy compatibility endpoint preserved
    path("api/auth/me/", MeAPIView.as_view(), name="legacy-auth-me"),

    # Versioned API v1 across all 8 Zepcart apps
    path("api/v1/accounts/", include("accounts.urls")),
    path("api/v1/products/", include("products.urls")),
    path("api/v1/cart/", include("cart.urls")),
    path("api/v1/orders/", include("orders.urls")),
    path("api/v1/payments/", include("payments.urls")),
    path("api/v1/promotions/", include("promotions.urls")),
    path("api/v1/reviews/", include("reviews.urls")),
    path("api/v1/adminpanel/", include("adminpanel.urls")),
]
