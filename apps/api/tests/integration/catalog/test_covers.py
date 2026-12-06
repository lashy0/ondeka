from asyncio import to_thread
from pathlib import Path

import pytest
from httpx import AsyncClient
from litestar.status_codes import HTTP_200_OK, HTTP_204_NO_CONTENT
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Release, Track


def _write_cover(path: Path, color: str) -> None:
    path.parent.mkdir(parents=True)

    with Image.new("RGB", (8, 8), color=color) as image:
        image.save(path)


@pytest.fixture
async def track_with_covers(
    db_session: AsyncSession,
    media_directory: Path,
) -> tuple[str, bytes]:
    covers = media_directory / "covers"
    release_cover_key = "releases/release-cover.png"
    track_cover_key = "tracks/track-cover.png"
    release_cover_path = covers / release_cover_key
    await to_thread(_write_cover, release_cover_path, "orange")
    await to_thread(_write_cover, covers / track_cover_key, "green")
    release_cover = await to_thread(release_cover_path.read_bytes)

    release = Release(
        title="Test Release",
        cover_storage_key=release_cover_key,
    )
    track = Track(
        title="Test Track",
        release=release,
        cover_storage_key=track_cover_key,
    )
    db_session.add(track)
    await db_session.commit()

    return f"/tracks/{track.id}", release_cover


async def test_replace_track_cover(
    client: AsyncClient,
    track_with_covers: tuple[str, bytes],
    cover_bytes: bytes,
) -> None:
    track_url, _ = track_with_covers
    uploaded = await client.put(
        f"{track_url}/cover",
        files={"file": ("cover.png", cover_bytes, "image/png")},
    )
    assert uploaded.status_code == HTTP_204_NO_CONTENT

    detail = await client.get(track_url)
    assert detail.status_code == HTTP_200_OK

    cover_url = detail.json()["coverUrl"]
    assert cover_url

    track_cover = await client.get(cover_url)
    assert track_cover.status_code == HTTP_200_OK
    assert track_cover.headers["Content-Type"] == "image/png"
    assert track_cover.content == cover_bytes


async def test_delete_track_cover_falls_back_to_release(
    client: AsyncClient,
    track_with_covers: tuple[str, bytes],
) -> None:
    track_url, release_cover = track_with_covers
    cover_url = f"{track_url}/cover"

    deleted = await client.delete(cover_url)
    assert deleted.status_code == HTTP_204_NO_CONTENT

    fallback = await client.get(cover_url)
    assert fallback.status_code == HTTP_200_OK
    assert fallback.content == release_cover
