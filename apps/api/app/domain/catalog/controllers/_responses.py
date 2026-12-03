from litestar.openapi.datastructures import ResponseSpec
from litestar.openapi.spec import Example
from litestar.status_codes import (
    HTTP_400_BAD_REQUEST,
    HTTP_413_REQUEST_ENTITY_TOO_LARGE,
    HTTP_415_UNSUPPORTED_MEDIA_TYPE,
)

from app.lib.schema import ErrorResponse

MULTIPART_OVERHEAD_BYTES = 64 * 1024


def error_response(status_code: int, detail: str) -> ResponseSpec:
    """Document a JSON error with the corresponding HTTP status."""
    return ResponseSpec(
        data_container=ErrorResponse,
        description=detail,
        generate_examples=False,
        examples=[
            Example(
                value={
                    "status_code": status_code,
                    "detail": detail,
                },
            ),
        ],
    )


def upload_errors() -> dict[int, ResponseSpec]:
    """Document file size and format errors for an upload."""
    return {
        HTTP_400_BAD_REQUEST: error_response(
            HTTP_400_BAD_REQUEST, "Expected a multipart form with one file"
        ),
        HTTP_413_REQUEST_ENTITY_TOO_LARGE: error_response(
            HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File exceeds the upload limit"
        ),
        HTTP_415_UNSUPPORTED_MEDIA_TYPE: error_response(
            HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Unsupported or invalid file"
        ),
    }
