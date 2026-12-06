from asyncio import to_thread
from collections import defaultdict
from contextlib import AsyncExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import SpooledTemporaryFile
from uuid import UUID, uuid4

import structlog
from advanced_alchemy.exceptions import NotFoundError
from advanced_alchemy.filters import LimitOffset
from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from advanced_alchemy.service import SQLAlchemyAsyncRepositoryReadService
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload, selectinload

from app.db.models import Artist, Release, Track, TrackArtist, TrackStatus
from app.lib.media.audio import read_audio
from app.lib.media.exceptions import InvalidMediaError
from app.lib.media.images import image_media_type, image_suffix
from app.lib.media.utils import hash_file, validate_file_size
from app.lib.storage import MediaStorage

_LOGGER = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TrackDetails:
    """Catalog data for a track and its cover availability."""

    track: Track
    has_cover: bool


class _TrackRepository(SQLAlchemyAsyncRepository[Track]):
    model_type = Track

    async def get_cover_keys(self, track_id: UUID) -> tuple[str | None, str | None]:
        """Return the track and release cover keys in preference order."""
        result = await self.session.execute(
            select(
                Track.cover_storage_key,
                Release.cover_storage_key,
            )
            .outerjoin(Track.release)
            .where(
                Track.id == track_id,
                Track.status == TrackStatus.READY,
            )
        )
        row = result.one_or_none()

        return (row[0], row[1]) if row is not None else (None, None)


class TrackService(SQLAlchemyAsyncRepositoryReadService[Track, _TrackRepository]):
    """Manage catalog tracks and their media."""

    repository_type = _TrackRepository
    loader_options = (
        joinedload(Track.release),
        selectinload(Track.artist_credits).joinedload(TrackArtist.artist),
    )

    async def list_tracks(self, pagination: LimitOffset) -> tuple[list[TrackDetails], int]:
        """Return a page of tracks in title order."""
        tracks, total = await self.get_many_and_count(
            pagination,
            order_by=[
                Track.title.asc(),
                Track.id.asc(),
            ],
            count_with_window_function=False,
            status=TrackStatus.READY,
        )

        return [self._track_details(track) for track in tracks], total

    async def get_track(self, track_id: UUID) -> TrackDetails:
        """Return one track with its release and credits."""
        track = await self.get_one(id=track_id, status=TrackStatus.READY)

        return self._track_details(track)

    async def create_track(
        self,
        file: SpooledTemporaryFile[bytes],
        filename: str,
        storage: MediaStorage,
        max_size: int,
    ) -> tuple[TrackDetails, bool]:
        """Create a track from audio or return a track with the same digest."""
        size = await to_thread(validate_file_size, file, max_size)
        digest = await to_thread(hash_file, file)
        session = self.repository.session

        async with session.begin():
            track = await self.get_one_or_none(sha256=digest)

        if track is None:
            track = await self._reserve_track(file, filename, size, digest)

        if track.status == TrackStatus.READY:
            return self._track_details(track), False

        return await self._complete_upload(track, file, storage)

    async def _reserve_track(
        self,
        file: SpooledTemporaryFile[bytes],
        filename: str,
        size: int,
        digest: str,
    ) -> Track:
        audio = await to_thread(read_audio, file)

        if audio.duration_ms > 2**31 - 1:
            raise InvalidMediaError("Invalid audio duration")

        fallback = PurePosixPath(filename.replace("\\", "/")).stem
        title = (audio.title or "").strip() or fallback
        track_id = uuid4()
        key = f"tracks/{track_id}{audio.suffix}"
        statement = (
            insert(Track)
            .values(
                id=track_id,
                title=title.replace("\0", "").strip() or "Untitled",
                status=TrackStatus.PENDING,
                storage_key=key,
                codec=audio.codec,
                duration_ms=audio.duration_ms,
                size_bytes=size,
                sha256=digest,
            )
            .on_conflict_do_nothing(index_elements=[Track.sha256])
            .returning(Track.id)
        )
        session = self.repository.session

        async with session.begin():
            created_id = await session.scalar(statement)

            if created_id is not None and audio.artists:
                await self._add_artist_credits(created_id, audio.artists)

            return await self.get_one(sha256=digest)

    async def _complete_upload(
        self,
        track: Track,
        file: SpooledTemporaryFile[bytes],
        storage: MediaStorage,
    ) -> tuple[TrackDetails, bool]:
        key = track.storage_key

        if key is None:
            raise ValueError(f"Pending track {track.id} has no storage key")

        async with AsyncExitStack() as cleanup:
            temporary_key = None

            if await to_thread(storage.find_file, key) is None:
                temporary_key = await cleanup.enter_async_context(storage.stage_file(key, file))

            async with self.repository.session.begin():
                current = await self._lock_track(track.id, include_pending=True)
                became_ready = current.status == TrackStatus.PENDING

                if became_ready:
                    if await to_thread(storage.find_file, key) is None:
                        if temporary_key is None:
                            raise FileNotFoundError(key)

                        await storage.move_file(temporary_key, key)

                    current.status = TrackStatus.READY
                    await self.repository.session.flush()

                return await self.get_track(current.id), became_ready

    async def _add_artist_credits(self, track_id: UUID, names: tuple[str, ...]) -> None:
        session = self.repository.session
        lock_keys = {
            int.from_bytes(sha256(f"catalog.artist:{name}".encode()).digest()[:8], signed=True)
            for name in names
        }

        # Acquire locks in the same order across uploads so a shared name is created once.
        for key in sorted(lock_keys):
            await session.execute(
                select(func.pg_advisory_xact_lock(key)),
            )

        existing_artists = await session.scalars(
            select(Artist).where(Artist.name.in_(names)),
        )
        artists_by_name: dict[str, list[Artist]] = defaultdict(list)

        for artist in existing_artists:
            artists_by_name[artist.name].append(artist)

        for position, name in enumerate(names, start=1):
            matches = artists_by_name[name]

            if len(matches) > 1:
                continue

            artist = matches[0] if matches else Artist(name=name)
            session.add(
                TrackArtist(
                    track_id=track_id,
                    artist=artist,
                    position=position,
                ),
            )

        await session.flush()

    async def delete_track(self, track_id: UUID, storage: MediaStorage) -> None:
        """Delete a track and clean up its files after committing."""
        session = self.repository.session

        async with session.begin():
            track = await self._lock_track(track_id)
            audio_key, cover_key = track.storage_key, track.cover_storage_key
            await session.delete(track)

        await self._remove_file(storage, audio_key)
        await self._remove_unused_cover(storage, cover_key)

    async def replace_cover(
        self,
        track_id: UUID,
        file: SpooledTemporaryFile[bytes],
        storage: MediaStorage,
        max_size: int,
    ) -> None:
        """Publish a new track cover and retire the previous one."""
        suffix = await to_thread(image_suffix, file, max_size)
        key = f"tracks/{track_id}/{uuid4()}{suffix}"

        async with self.repository.session.begin():
            track = await self._lock_track(track_id)
            previous_key = track.cover_storage_key
            track.cover_storage_key = key
            await self.repository.session.flush()
            await to_thread(storage.write_file, f"covers/{key}", file)

        await self._remove_unused_cover(storage, previous_key)

    async def delete_cover(self, track_id: UUID, storage: MediaStorage) -> None:
        """Remove the track cover so the release cover can be used again."""
        async with self.repository.session.begin():
            track = await self._lock_track(track_id)
            key = track.cover_storage_key
            track.cover_storage_key = None

        await self._remove_unused_cover(storage, key)

    async def get_cover(self, track_id: UUID, storage: MediaStorage) -> tuple[Path, str] | None:
        """Find the track's cover, falling back to the release's cover."""
        keys = await self.repository.get_cover_keys(track_id)

        for key in keys:
            if key is None:
                continue

            storage_key = (PurePosixPath("covers") / key).as_posix()
            path = await to_thread(storage.find_file, storage_key)

            if path is None:
                continue

            media_type = image_media_type(path.suffix)

            if media_type is not None:
                return path, media_type

        return None

    async def _lock_track(self, track_id: UUID, *, include_pending: bool = False) -> Track:
        track = await self.repository.session.get(
            Track, track_id, with_for_update=True, populate_existing=True
        )

        if track is None or (not include_pending and track.status != TrackStatus.READY):
            raise NotFoundError("Track not found")

        return track

    async def _remove_unused_cover(self, storage: MediaStorage, key: str | None) -> None:
        if key is None:
            return

        is_shared = await self.repository.session.scalar(
            select(
                or_(
                    select(Track.id).where(Track.cover_storage_key == key).exists(),
                    select(Release.id).where(Release.cover_storage_key == key).exists(),
                )
            )
        )

        if not is_shared:
            storage_key = (PurePosixPath("covers") / key).as_posix()
            await self._remove_file(storage, storage_key)

    @staticmethod
    async def _remove_file(storage: MediaStorage, key: str | None) -> None:
        if key is None:
            return

        try:
            await to_thread(storage.delete_file, key)
        except OSError:
            _LOGGER.warning(
                "Unable to remove unused media file",
                storage_key=key,
                exc_info=True,
            )

    @staticmethod
    def _track_details(track: Track) -> TrackDetails:
        release = track.release
        cover_key = track.cover_storage_key or (release.cover_storage_key if release else None)

        return TrackDetails(
            track=track,
            has_cover=bool(cover_key),
        )
