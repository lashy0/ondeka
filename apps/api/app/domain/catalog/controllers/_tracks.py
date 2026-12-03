from uuid import UUID

from advanced_alchemy.filters import LimitOffset
from advanced_alchemy.service import OffsetPagination
from litestar import Controller, Request, Response, Router, delete, get, post
from litestar.di import NamedDependency, Provide
from litestar.exceptions import HTTPException
from litestar.exceptions.http_exceptions import RequestEntityTooLarge
from litestar.openapi.datastructures import ResponseSpec
from litestar.openapi.spec import Example
from litestar.params import FromPath, MultipartBody, SkipValidation
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_415_UNSUPPORTED_MEDIA_TYPE,
)

from app.domain.catalog import schemas as s
from app.domain.catalog.deps import (
    provide_media_storage,
    provide_track_pagination,
    provide_track_service,
)
from app.domain.catalog.services import TrackDetails, TrackService
from app.lib.media.exceptions import InvalidMediaError, MediaTooLargeError
from app.lib.schema import ErrorResponse
from app.lib.storage import MediaStorage
from app.settings import Settings, get_settings

from ._covers import TRACK_COVER_ROUTE
from ._responses import MULTIPART_OVERHEAD_BYTES, error_response, upload_errors


def _track_response(request: Request, details: TrackDetails) -> s.CatalogTrack:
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
        cover_url=cover_url,
    )


class TrackController(Controller):
    """Read, add, and delete tracks in the music catalog."""

    path = "/tracks"
    tags = ["Catalog"]
    dependencies = {
        "track_service": Provide(provide_track_service, sync_to_thread=False),
        "storage": Provide(provide_media_storage, sync_to_thread=False),
    }
    multipart_form_part_limit = 1

    def __init__(self, owner: Router) -> None:
        super().__init__(owner)
        self.request_max_body_size = (
            get_settings().media.max_audio_size_bytes + MULTIPART_OVERHEAD_BYTES
        )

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

    @post(
        path="/",
        operation_id="CatalogCreateTrack",
        name="catalog:tracks:create",
        summary="Add a track from an audio file",
        status_code=HTTP_201_CREATED,
        response_description="The newly created track",
        responses={
            HTTP_200_OK: ResponseSpec(
                data_container=s.CatalogTrack,
                description="The existing track for the same file",
            ),
            **upload_errors(),
        },
    )
    async def create_track(
        self,
        data: MultipartBody[s.FileUpload],
        request: Request,
        track_service: NamedDependency[TrackService],
        storage: NamedDependency[MediaStorage],
        settings: NamedDependency[Settings],
    ) -> Response[s.CatalogTrack]:
        """Store the audio file, returning the existing track for a duplicate."""
        file = data["file"]

        try:
            track, created = await track_service.create_track(
                file.file,
                file.filename,
                storage,
                settings.media.max_audio_size_bytes,
            )
        except MediaTooLargeError as exc:
            raise RequestEntityTooLarge(str(exc)) from exc
        except InvalidMediaError as exc:
            raise HTTPException(
                status_code=HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
            ) from exc

        return Response(
            content=_track_response(request, track),
            status_code=HTTP_201_CREATED if created else HTTP_200_OK,
            headers={
                "Location": request.url_for("catalog:tracks:get", track_id=track.track.id),
            },
        )

    @delete(
        path="/{track_id:uuid}",
        operation_id="CatalogDeleteTrack",
        name="catalog:tracks:delete",
        summary="Delete a track",
        status_code=HTTP_204_NO_CONTENT,
        responses={
            HTTP_404_NOT_FOUND: error_response(HTTP_404_NOT_FOUND, "Track not found"),
        },
    )
    async def delete_track(
        self,
        track_id: FromPath[UUID],
        track_service: NamedDependency[TrackService],
        storage: NamedDependency[MediaStorage],
    ) -> None:
        """Delete the track along with its files."""
        await track_service.delete_track(track_id, storage)
