from asyncio import to_thread
from dataclasses import dataclass
from mimetypes import MimeTypes
from pathlib import Path, PurePosixPath
from uuid import UUID

from advanced_alchemy.filters import LimitOffset
from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from advanced_alchemy.service import SQLAlchemyAsyncRepositoryReadService
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from app.db.models import AudioFile, Release, Track, TrackArtist
from app.lib.storage import MediaStorage

_MIME_TYPES = MimeTypes()
_COVER_SUFFIXES = {".jpeg", ".jpg", ".png", ".webp"}


@dataclass(frozen=True, slots=True)
class TrackDetails:
    """Catalog data for a track and its default audio version."""

    track: Track
    duration_ms: int | None
    has_cover: bool


class _TrackRepository(SQLAlchemyAsyncRepository[Track]):
    model_type = Track

    async def get_cover_keys(
        self,
        track_id: UUID,
    ) -> tuple[str | None, str | None]:
        """Return the track and release cover keys in preference order."""
        result = await self.session.execute(
            select(
                Track.cover_storage_key,
                Release.cover_storage_key,
            )
            .outerjoin(Track.release)
            .where(Track.id == track_id)
        )
        row = result.one_or_none()

        return (row[0], row[1]) if row is not None else (None, None)


class TrackService(SQLAlchemyAsyncRepositoryReadService[Track, _TrackRepository]):
    """Read tracks and their catalog metadata."""

    repository_type = _TrackRepository
    loader_options = (
        joinedload(Track.release),
        selectinload(Track.artist_credits).joinedload(TrackArtist.artist),
        selectinload(Track.audio_files).load_only(
            AudioFile.id,
            AudioFile.created_at,
            AudioFile.duration_ms,
            raiseload=True,
        ),
    )

    async def list_tracks(
        self,
        pagination: LimitOffset,
    ) -> tuple[list[TrackDetails], int]:
        """Return a page of tracks in title order."""
        tracks, total = await self.get_many_and_count(
            pagination,
            order_by=[
                Track.title.asc(),
                Track.id.asc(),
            ],
            count_with_window_function=False,
        )

        return [self._track_details(track) for track in tracks], total

    async def get_track(
        self,
        track_id: UUID,
    ) -> TrackDetails:
        """Return one track with its release and credits."""
        track = await self.get(track_id)

        return self._track_details(track)

    async def get_cover(
        self,
        track_id: UUID,
        storage: MediaStorage,
    ) -> tuple[Path, str] | None:
        """Find the track's cover, falling back to the release's cover."""
        keys = await self.repository.get_cover_keys(track_id)

        for key in keys:
            if key is None:
                continue

            storage_key = (PurePosixPath("covers") / key).as_posix()
            path = await to_thread(storage.find_file, storage_key)

            if path is None or path.suffix.lower() not in _COVER_SUFFIXES:
                continue

            media_type, _ = _MIME_TYPES.guess_file_type(path)

            if media_type is not None:
                return path, media_type

        return None

    @staticmethod
    def _track_details(track: Track) -> TrackDetails:
        release = track.release
        cover_key = track.cover_storage_key or (release.cover_storage_key if release else None)
        default_audio_file = min(
            track.audio_files,
            key=lambda audio_file: (audio_file.created_at, audio_file.id),
            default=None,
        )

        return TrackDetails(
            track=track,
            duration_ms=default_audio_file.duration_ms if default_audio_file is not None else None,
            has_cover=bool(cover_key),
        )
