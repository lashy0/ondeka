from uuid import UUID

from litestar import Controller, MediaType, Router, delete, get, put
from litestar.di import NamedDependency, Provide
from litestar.exceptions import HTTPException, NotFoundException
from litestar.exceptions.http_exceptions import RequestEntityTooLarge
from litestar.params import FromPath, MultipartBody
from litestar.response import File
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_204_NO_CONTENT,
    HTTP_404_NOT_FOUND,
    HTTP_415_UNSUPPORTED_MEDIA_TYPE,
)

from app.domain.catalog.deps import provide_media_storage, provide_track_service
from app.domain.catalog.schemas import FileUpload
from app.domain.catalog.services import TrackService
from app.lib.media.exceptions import InvalidMediaError, MediaTooLargeError
from app.lib.storage import MediaStorage
from app.settings import Settings, get_settings

from ._responses import MULTIPART_OVERHEAD_BYTES, error_response, upload_errors

TRACK_COVER_ROUTE = "catalog:tracks:cover"


class TrackCoverController(Controller):
    """Read, replace, or remove a track's cover image."""

    path = "/tracks/{track_id:uuid}/cover"
    tags = ["Catalog"]
    dependencies = {
        "track_service": Provide(provide_track_service, sync_to_thread=False),
        "storage": Provide(provide_media_storage, sync_to_thread=False),
    }
    multipart_form_part_limit = 1

    def __init__(self, owner: Router) -> None:
        super().__init__(owner)
        self.request_max_body_size = (
            get_settings().media.max_cover_size_bytes + MULTIPART_OVERHEAD_BYTES
        )

    @get(
        path="/",
        operation_id="CatalogGetTrackCover",
        name=TRACK_COVER_ROUTE,
        summary="Get a track cover",
        status_code=HTTP_200_OK,
        media_type="image/*",
        content_media_type="image/*",
        response_description="Track or release cover image",
        responses={
            HTTP_404_NOT_FOUND: error_response(HTTP_404_NOT_FOUND, "Track cover not found"),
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
            headers={
                "Cache-Control": "no-cache",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @put(
        path="/",
        operation_id="CatalogReplaceTrackCover",
        name="catalog:tracks:cover:replace",
        summary="Upload or replace a track cover",
        status_code=HTTP_204_NO_CONTENT,
        responses={
            HTTP_404_NOT_FOUND: error_response(HTTP_404_NOT_FOUND, "Track not found"),
            **upload_errors(),
        },
    )
    async def replace_cover(
        self,
        track_id: FromPath[UUID],
        data: MultipartBody[FileUpload],
        track_service: NamedDependency[TrackService],
        storage: NamedDependency[MediaStorage],
        settings: NamedDependency[Settings],
    ) -> None:
        """Store a JPEG, PNG or WebP cover for the track."""
        try:
            await track_service.replace_cover(
                track_id,
                data["file"].file,
                storage,
                settings.media.max_cover_size_bytes,
            )
        except MediaTooLargeError as exc:
            raise RequestEntityTooLarge(str(exc)) from exc
        except InvalidMediaError as exc:
            raise HTTPException(
                status_code=HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=str(exc),
            ) from exc

    @delete(
        path="/",
        operation_id="CatalogDeleteTrackCover",
        name="catalog:tracks:cover:delete",
        summary="Remove a track cover",
        status_code=HTTP_204_NO_CONTENT,
        responses={
            HTTP_404_NOT_FOUND: error_response(HTTP_404_NOT_FOUND, "Track not found"),
        },
    )
    async def delete_cover(
        self,
        track_id: FromPath[UUID],
        track_service: NamedDependency[TrackService],
        storage: NamedDependency[MediaStorage],
    ) -> None:
        """Remove the track cover and fall back to its release cover."""
        await track_service.delete_cover(track_id, storage)
