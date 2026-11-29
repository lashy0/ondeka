from uuid import UUID

from advanced_alchemy.filters import LimitOffset
from advanced_alchemy.service import OffsetPagination
from litestar import Controller, MediaType, Request, get
from litestar.di import NamedDependency, Provide
from litestar.exceptions import NotFoundException
from litestar.openapi.datastructures import ResponseSpec
from litestar.openapi.spec import Example
from litestar.params import FromPath, SkipValidation
from litestar.response import File
from litestar.status_codes import HTTP_200_OK, HTTP_400_BAD_REQUEST, HTTP_404_NOT_FOUND

from app.domain.catalog import schemas as s
from app.domain.catalog.deps import (
    provide_media_storage,
    provide_track_pagination,
    provide_track_service,
)
from app.domain.catalog.services import TrackDetails, TrackService
from app.lib.schema import ErrorResponse
from app.lib.storage import MediaStorage

TRACK_COVER_ROUTE = "catalog:tracks:cover"


def _track_response(
    request: Request,
    details: TrackDetails,
) -> s.CatalogTrack:
    cover_url = (
        request.url_for(
            TRACK_COVER_ROUTE,
            track_id=details.track.id,
        )
        if details.has_cover
        else None
    )

    return s.CatalogTrack.from_model(
        details.track,
        duration_ms=details.duration_ms,
        cover_url=cover_url,
    )


class TrackController(Controller):
    """Read tracks from the music catalog."""

    path = "/tracks"
    tags = ["Catalog"]
    dependencies = {"track_service": Provide(provide_track_service, sync_to_thread=False)}

    @get(
        path="/",
        operation_id="CatalogListTracks",
        name="catalog:tracks:list",
        summary="List tracks",
        status_code=HTTP_200_OK,
        response_description="Track page with the total number of tracks",
        responses={
            HTTP_400_BAD_REQUEST: ResponseSpec(
                data_container=ErrorResponse,
                description="Invalid limit or offset",
                generate_examples=False,
                examples=[
                    Example(
                        value={
                            "status_code": HTTP_400_BAD_REQUEST,
                            "detail": "Validation failed for GET /tracks?limit=0",
                            "extra": [
                                {
                                    "message": "Expected `int` >= 1",
                                    "key": "limit",
                                    "source": "query",
                                },
                            ],
                        },
                    ),
                ],
            ),
        },
        dependencies={
            "pagination": Provide(provide_track_pagination, sync_to_thread=False),
        },
    )
    async def list_tracks(
        self,
        request: Request,
        track_service: NamedDependency[TrackService],
        pagination: NamedDependency[SkipValidation[LimitOffset]],
    ) -> OffsetPagination[s.CatalogTrack]:
        """Return a paginated list of tracks."""
        tracks, total = await track_service.list_tracks(pagination)

        return OffsetPagination(
            items=[_track_response(request, track) for track in tracks],
            limit=pagination.limit,
            offset=pagination.offset,
            total=total,
        )

    @get(
        path="/{track_id:uuid}",
        operation_id="CatalogGetTrack",
        name="catalog:tracks:get",
        summary="Get a track",
        status_code=HTTP_200_OK,
        response_description="The requested track",
        responses={
            HTTP_404_NOT_FOUND: ResponseSpec(
                data_container=ErrorResponse,
                description="Track not found",
                generate_examples=False,
                examples=[
                    Example(
                        value={
                            "status_code": HTTP_404_NOT_FOUND,
                            "detail": "No item found when one was expected",
                        },
                    ),
                ],
            ),
        },
    )
    async def get_track(
        self,
        track_id: FromPath[UUID],
        request: Request,
        track_service: NamedDependency[TrackService],
    ) -> s.CatalogTrack:
        """Return a track by its ID."""
        track = await track_service.get_track(track_id)

        return _track_response(request, track)

    @get(
        path="/{track_id:uuid}/cover",
        operation_id="CatalogGetTrackCover",
        name=TRACK_COVER_ROUTE,
        summary="Get a track cover",
        status_code=HTTP_200_OK,
        media_type="image/*",
        content_media_type="image/*",
        response_description="Track or release cover image",
        responses={
            HTTP_404_NOT_FOUND: ResponseSpec(
                data_container=ErrorResponse,
                description="Track not found or no cover is available for the track or its release",
                generate_examples=False,
                examples=[
                    Example(
                        value={
                            "status_code": HTTP_404_NOT_FOUND,
                            "detail": "Track cover not found",
                        },
                    ),
                ],
            ),
        },
        dependencies={
            "storage": Provide(provide_media_storage, sync_to_thread=False),
        },
    )
    async def get_track_cover(
        self,
        track_id: FromPath[UUID],
        track_service: NamedDependency[TrackService],
        storage: NamedDependency[MediaStorage],
    ) -> File:
        """Serve the track cover or fall back to its release cover."""
        cover = await track_service.get_cover(track_id, storage)

        if cover is None:
            raise NotFoundException(
                "Track cover not found",
                headers={"Content-Type": MediaType.JSON},
            )

        path, media_type = cover

        return File(
            path=path,
            media_type=media_type,
            content_disposition_type="inline",
            filename=f"cover{path.suffix.lower()}",
            headers={"X-Content-Type-Options": "nosniff"},
        )
