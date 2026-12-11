"""Consistent DRF exception formatting aligned with docs/SYSTEM_DESIGN.md."""

from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    """Wrap DRF error responses in the standard {error: {code, message, details}} envelope."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    code = getattr(exc, "default_code", "error")
    if hasattr(exc, "get_codes"):
        codes = exc.get_codes()
        if isinstance(codes, str):
            code = codes

    if isinstance(response.data, dict) and "detail" in response.data and len(response.data) == 1:
        message = str(response.data["detail"])
        details = {}
    elif isinstance(response.data, dict):
        message = "Request validation failed."
        details = response.data
    elif isinstance(response.data, list):
        message = " ".join(str(item) for item in response.data)
        details = {"non_field_errors": response.data}
    else:
        message = str(response.data)
        details = {}

    response.data = {
        "error": {
            "code": str(code),
            "message": message,
            "details": details,
        }
    }
    return response
