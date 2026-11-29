from uuid import UUID

from app.lib.schema import CamelizeBaseStruct


class ArtistSummary(CamelizeBaseStruct):
    """An artist credited on a track."""

    id: UUID
    name: str
