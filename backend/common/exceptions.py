from rest_framework import status
from rest_framework.views import exception_handler
from common.responses import api_response
from common.storage.s3 import S3StorageError


def custom_exception_handler(exc, context):
    if isinstance(exc, S3StorageError):
        return api_response(
            success=False,
            message=str(exc),
            errors={"storage": [str(exc)]},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)
    if response is None:
        return None

    detail_msg = "Request failed."
    if isinstance(response.data, dict) and "detail" in response.data:
        detail_msg = str(response.data["detail"])
    elif isinstance(response.data, list) and response.data:
        detail_msg = str(response.data[0])

    return api_response(
        success=False,
        message=detail_msg,
        errors=response.data,
        status_code=response.status_code,
    )
