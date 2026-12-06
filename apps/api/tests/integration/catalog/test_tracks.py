import pytest
from httpx import AsyncClient, Response
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_404_NOT_FOUND,
    HTTP_500_INTERNAL_SERVER_ERROR,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Track, TrackStatus
from app.lib.storage import MediaStorage


@pytest.fixture
async def uploaded_track(client: AsyncClient, mp3_bytes: bytes) -> Response:
    response = await client.post(
        "/tracks",
        files={"file": ("bing_bong.mp3", mp3_bytes, "audio/mpeg")},
    )
    assert response.status_code == HTTP_201_CREATED

    return response


async def test_upload_track(
    client: AsyncClient,
    mp3_bytes: bytes,
) -> None:
    response = await client.post(
        "/tracks",
        files={"file": ("bing_bong.mp3", mp3_bytes, "audio/mpeg")},
    )
    assert response.status_code == HTTP_201_CREATED

    track = response.json()
    assert track["title"] == "Bing Bong"
    assert track["durationMs"] == 1306
    assert [artist["name"] for artist in track["artists"]] == ["Test Artist B", "Test Artist A"]

    detail = await client.get(response.headers["Location"])
    assert detail.status_code == HTTP_200_OK
    assert detail.json() == track


async def test_upload_duplicate_track(
    client: AsyncClient,
    uploaded_track: Response,
    mp3_bytes: bytes,
) -> None:
    duplicate = await client.post(
        "/tracks",
        files={"file": ("renamed.mp3", mp3_bytes, "audio/mpeg")},
    )
    assert duplicate.status_code == HTTP_200_OK
    assert duplicate.json()["id"] == uploaded_track.json()["id"]

    response = await client.get("/tracks")
    assert response.status_code == HTTP_200_OK

    page = response.json()
    assert page["total"] == 1
    assert page["items"] == [uploaded_track.json()]


@pytest.mark.parametrize(
    "after_publication",
    [False, True],
    ids=["before-rename", "after-rename"],
)
async def test_retry_pending_track_upload(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    mp3_bytes: bytes,
    after_publication: bool,
) -> None:
    move_file = MediaStorage.move_file

    async def fail_move(storage: MediaStorage, source_key: str, destination_key: str) -> None:
        if after_publication:
            await move_file(storage, source_key, destination_key)

        raise OSError("Unable to publish track")

    files = {"file": ("bing_bong.mp3", mp3_bytes, "audio/mpeg")}

    with monkeypatch.context() as patch:
        patch.setattr(MediaStorage, "move_file", fail_move)
        failed = await client.post("/tracks", files=files)

    assert failed.status_code == HTTP_500_INTERNAL_SERVER_ERROR

    pending = await db_session.scalar(select(Track))
    assert pending is not None
    assert pending.status == TrackStatus.PENDING

    retry = await client.post("/tracks", files=files)
    assert retry.status_code == HTTP_201_CREATED
    assert retry.json()["id"] == str(pending.id)


async def test_pending_tracks_are_hidden(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    track = Track(title="Pending track", status=TrackStatus.PENDING)
    db_session.add(track)
    await db_session.commit()

    page = await client.get("/tracks")
    assert page.status_code == HTTP_200_OK
    assert page.json()["total"] == 0
    assert page.json()["items"] == []

    detail = await client.get(f"/tracks/{track.id}")
    assert detail.status_code == HTTP_404_NOT_FOUND


async def test_delete_track(client: AsyncClient, uploaded_track: Response) -> None:
    track_url = uploaded_track.headers["Location"]
    deleted = await client.delete(track_url)
    assert deleted.status_code == HTTP_204_NO_CONTENT
    assert not deleted.content

    detail = await client.get(track_url)
    assert detail.status_code == HTTP_404_NOT_FOUND
