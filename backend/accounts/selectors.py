from django.db.models import QuerySet
from accounts.models import Address, SellerDocument, SellerProfile, User


def get_user_by_email(email: str) -> User | None:
    return User.objects.filter(email=email.strip().lower()).first()


def get_user_addresses(user: User) -> QuerySet[Address]:
    return Address.objects.filter(user=user).order_by("-is_default", "-updated_at")


def get_seller_documents(seller: SellerProfile) -> QuerySet[SellerDocument]:
    return SellerDocument.objects.filter(seller=seller).order_by("-uploaded_at")
