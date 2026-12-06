from asyncio import CancelledError, Event, TaskGroup, get_running_loop, to_thread, wait_for
from io import BytesIO
from pathlib import Path
from threading import Event as ThreadEvent
from typing import BinaryIO

import pytest

from app.lib import storage
from app.lib.storage import MediaStorage


@pytest.fixture
def media_storage(tmp_path: Path) -> MediaStorage:
    return MediaStorage(tmp_path)


def test_write_file_replaces_content(media_storage: MediaStorage, tmp_path: Path) -> None:
    destination = tmp_path / "track.mp3"
    destination.write_bytes(b"old audio")

    media_storage.write_file("track.mp3", BytesIO(b"new audio"))

    assert media_storage.find_file("track.mp3") == destination
    assert destination.read_bytes() == b"new audio"
    assert list(tmp_path.iterdir()) == [destination]


def test_delete_file_is_idempotent(media_storage: MediaStorage, tmp_path: Path) -> None:
    destination = tmp_path / "track.mp3"
    destination.write_bytes(b"audio")

    media_storage.delete_file("track.mp3")
    media_storage.delete_file("track.mp3")

    assert not destination.exists()


def test_write_file_rejects_path_outside_storage(tmp_path: Path) -> None:
    media_storage = MediaStorage(tmp_path / "media")

    with pytest.raises(ValueError, match="Invalid media key"):
        media_storage.write_file("../track.mp3", BytesIO(b"audio"))

    assert not (tmp_path / "track.mp3").exists()


async def test_move_file_publishes_staged_file(media_storage: MediaStorage, tmp_path: Path) -> None:
    key = "tracks/track.mp3"
    destination = tmp_path / key

    async with media_storage.stage_file(key, BytesIO(b"audio")) as temporary_key:
        assert await to_thread(media_storage.find_file, key) is None
        await media_storage.move_file(temporary_key, key)

    assert await to_thread(destination.read_bytes) == b"audio"
    assert await to_thread(media_storage.find_file, temporary_key) is None


async def test_stage_file_discards_unpublished_copy(media_storage: MediaStorage) -> None:
    async with media_storage.stage_file("track.mp3", BytesIO(b"audio")) as temporary_key:
        assert await to_thread(media_storage.find_file, temporary_key) is not None

    assert await to_thread(media_storage.find_file, temporary_key) is None


async def test_stage_file_cleans_up_after_cancellation(
    media_storage: MediaStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loop = get_running_loop()
    copying_started = Event()
    resume_copy = ThreadEvent()
    copy_file = storage.copyfileobj

    def pause_copy(source: BinaryIO, destination: BinaryIO) -> None:
        loop.call_soon_threadsafe(copying_started.set)

        if not resume_copy.wait(15):
            raise TimeoutError("Test did not resume the file copy")

        copy_file(source, destination)

    async def stage_upload() -> None:
        async with media_storage.stage_file("track.mp3", BytesIO(b"audio")):
            pytest.fail("The upload was cancelled before staging finished")

    monkeypatch.setattr(storage, "copyfileobj", pause_copy)

    async with TaskGroup() as tasks:
        upload = tasks.create_task(stage_upload())

        try:
            await wait_for(copying_started.wait(), timeout=10)
            upload.cancel()
        finally:
            resume_copy.set()

        with pytest.raises(CancelledError):
            await upload

    assert not await to_thread(lambda: any(tmp_path.iterdir()))
