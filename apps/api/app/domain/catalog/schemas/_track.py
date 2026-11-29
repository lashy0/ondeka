from typing import TYPE_CHECKING
from uuid import UUID

from app.lib.schema import CamelizeBaseStruct

from ._artist import ArtistSummary
from ._release import ReleaseSummary

if TYPE_CHECKING:
    from app.db.models import Track


class CatalogTrack(CamelizeBaseStruct):
    """A track with its release and ordered artist credits."""

    id: UUID
    title: str
    duration_ms: int | None
    cover_url: str | None
    release: ReleaseSummary | None
    artists: list[ArtistSummary]
    disc_number: int | None
    track_number: int | None

    @classmethod
    def from_model(
        cls,
        track: Track,
        *,
        duration_ms: int | None,
        cover_url: str | None,
    ) -> CatalogTrack:
        """Build the HTTP representation of a track."""
        release = track.release
        release_summary = None

        if release is not None:
            release_summary = ReleaseSummary(
                id=release.id,
                title=release.title,
                year=release.year,
            )

        return cls(
            id=track.id,
            title=track.title,
            duration_ms=duration_ms,
            cover_url=cover_url,
            release=release_summary,
            artists=[
                ArtistSummary(
                    id=credit.artist.id,
                    name=credit.artist.name,
                )
                for credit in track.artist_credits
            ],
            disc_number=track.disc_number,
            track_number=track.track_number,
        )
