from rest_framework.permissions import BasePermission


class IsSuperAdmin(BasePermission):
    """#SA Superadmin only."""
    message = "Superadmin privileges are required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and (getattr(user, "role", None) == "SUPERADMIN" or user.is_superuser)
        )


class IsAdminOrSuperAdmin(BasePermission):
    """#A Admin (and #SA Superadmin) access."""
    message = "Admin privileges are required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and (getattr(user, "role", None) in {"ADMIN", "SUPERADMIN"} or user.is_superuser)
        )


class IsSellerUser(BasePermission):
    """#S Any authenticated Seller (including pending KYC onboarding)."""
    message = "Seller account access is required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and getattr(user, "role", None) == "SELLER"
        )


class IsApprovedSeller(BasePermission):
    """#S Seller whose KYC verification status is APPROVED."""
    message = "An approved seller account is required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active and getattr(user, "role", None) == "SELLER"):
            return False
        profile = getattr(user, "seller_profile", None)
        return bool(profile and profile.verification_status == "APPROVED")


class IsCustomer(BasePermission):
    """#C Customer account access."""
    message = "Customer account access is required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and getattr(user, "role", None) == "CUSTOMER"
        )
