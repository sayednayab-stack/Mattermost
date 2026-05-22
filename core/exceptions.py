import logging
import traceback

from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status

logger = logging.getLogger(__name__)


def rezolv_exception_handler(exc, context):
    """
    Custom exception handler that returns consistent JSON error responses.
    """
    # Log the full traceback for unhandled exceptions
    logger.error(
        "Unhandled exception: %s\n%s",
        exc,
        "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
    )

    response = exception_handler(exc, context)

    if response is not None:
        # Wrap in consistent error format
        errors = response.data
        if isinstance(errors, dict):
            # Extract first error message for a clean response
            first_error = None
            for field, messages in errors.items():
                if isinstance(messages, list) and messages:
                    first_error = str(messages[0])
                    break
                elif isinstance(messages, str):
                    first_error = messages
                    break
            response.data = {
                "error": first_error or "An error occurred",
                "detail": errors,
            }
        else:
            response.data = {
                "error": str(errors) if errors else "An error occurred",
            }
    else:
        # Unhandled exceptions
        response = Response(
            {"error": "An unexpected error occurred"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    return response
