"""One error shape for the frontend: {"error": "<code>", "detail": ..., "fields": {...}}."""
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class ApiError(exceptions.APIException):
    def __init__(self, code, detail="", status_code=400):
        self.status_code = status_code
        self.code = code
        super().__init__(detail or code, code)


def handler(exc, context):
    if isinstance(exc, ApiError):
        return Response({"error": exc.code, "detail": str(exc.detail)}, status=exc.status_code)
    response = exception_handler(exc, context)
    if response is None:
        return None
    codes = {status.HTTP_401_UNAUTHORIZED: "authentication_required", status.HTTP_403_FORBIDDEN: "forbidden",
             status.HTTP_404_NOT_FOUND: "not_found", status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
             status.HTTP_429_TOO_MANY_REQUESTS: "too_many_requests"}
    if isinstance(exc, exceptions.NotAuthenticated) or isinstance(exc, exceptions.AuthenticationFailed):
        response.status_code = 401
    if response.status_code == 400 and isinstance(response.data, dict):
        response.data = {"error": "validation_error", "detail": "Some fields are invalid.", "fields": response.data}
    elif response.status_code == 400 and isinstance(response.data, list):
        response.data = {"error": "validation_error", "detail": " ".join(map(str, response.data))}
    else:
        detail = response.data.get("detail", "") if isinstance(response.data, dict) else response.data
        response.data = {"error": codes.get(response.status_code, "error"), "detail": str(detail)}
    return response
