from typing import Any

import msgspec


class BaseStruct(msgspec.Struct):
    """Base class for shared API schemas."""


class CamelizeBaseStruct(BaseStruct, rename="camel"):
    """Base class for API schemas with camelCase serialized field names."""


class ErrorResponse(BaseStruct):
    """JSON body returned by the framework for an HTTP error."""

    status_code: int
    detail: str
    extra: dict[str, Any] | list[Any] | None = None
