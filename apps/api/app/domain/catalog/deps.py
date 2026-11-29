from typing import Annotated

from advanced_alchemy.filters import LimitOffset
from litestar.di import NamedDependency
from litestar.params import QueryParameter
from sqlalchemy.ext.asyncio import AsyncSession

from app.lib.storage import MediaStorage
from app.settings import Settings

from .services import TrackService


def provide_track_service(db_session: NamedDependency[AsyncSession]) -> TrackService:
    """Provide the track service for the current database session."""
    return TrackService(session=db_session)


def provide_media_storage(settings: NamedDependency[Settings]) -> MediaStorage:
    """Provide access to the configured media directory."""
    return MediaStorage(settings.media.directory)


def provide_track_pagination(
    limit: Annotated[int, QueryParameter(ge=1, le=100)] = 20,
    offset: Annotated[int, QueryParameter(ge=0, le=2**31 - 1)] = 0,
) -> LimitOffset:
    """Validate the requested page and build a repository filter."""
    return LimitOffset(limit=limit, offset=offset)
