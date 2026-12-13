from typing import Any
from rest_framework import status
from rest_framework.response import Response


def api_response(
    *,
    success: bool = True,
    message: str = "OK",
    data: Any = None,
    errors: Any = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    payload = {
        "success": success,
        "message": message,
        "data": data,
    }
    if errors is not None:
        payload["errors"] = errors
    return Response(payload, status=status_code)
