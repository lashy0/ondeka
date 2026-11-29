from uuid import UUID

from app.lib.schema import CamelizeBaseStruct


class ReleaseSummary(CamelizeBaseStruct):
    """The release a track appears on."""

    id: UUID
    title: str
    year: int | None
