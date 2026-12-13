from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"


class OTPSendRateThrottle(AnonRateThrottle):
    scope = "otp_send"


class OTPVerifyRateThrottle(AnonRateThrottle):
    scope = "otp_verify"


class SearchListRateThrottle(UserRateThrottle):
    scope = "search_list"
