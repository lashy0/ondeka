from asyncio import CancelledError, create_task, shield, to_thread, wait
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from tempfile import NamedTemporaryFile, SpooledTemporaryFile
from typing import BinaryIO


class MediaStorage:
    """Access local media files by keys relative to a shared root."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def find_file(self, key: str) -> Path | None:
        """Return an existing file inside the media root."""
        path = self._path_for_key(key)

        if path is not None and path.is_file():
            return path.resolve()

        return None

    def write_file(self, key: str, source: BinaryIO | SpooledTemporaryFile[bytes]) -> None:
        """Publish a complete file atomically at the given key."""
        temporary_key = self._stage_file(key, source)

        try:
            self._move_file(temporary_key, key)
        finally:
            self.delete_file(temporary_key)

    @asynccontextmanager
    async def stage_file(
        self,
        key: str,
        source: BinaryIO | SpooledTemporaryFile[bytes],
    ) -> AsyncGenerator[str]:
        """Yield the key of a temporary copy beside the destination and clean it up on exit."""
        copying = create_task(to_thread(self._stage_file, key, source))

        try:
            yield await shield(copying)
        finally:
            # The worker may still be reading the request file after cancellation.
            await wait((copying,))

            if not copying.cancelled() and copying.exception() is None:
                await to_thread(self.delete_file, copying.result())

    async def move_file(self, source_key: str, destination_key: str) -> None:
        """Atomically move a file to another key on the same filesystem."""
        moving = create_task(to_thread(self._move_file, source_key, destination_key))

        try:
            await shield(moving)
        except CancelledError:
            # Keep the caller's row lock until the worker has finished the rename.
            await wait((moving,))

            if not moving.cancelled():
                moving.exception()

            raise

    def delete_file(self, key: str) -> None:
        """Remove a file at the key if it exists."""
        path = self._path_for_key(key)

        if path is not None and path.is_file():
            path.unlink(missing_ok=True)

    def _stage_file(
        self,
        key: str,
        source: BinaryIO | SpooledTemporaryFile[bytes],
    ) -> str:
        path = self._require_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None

        try:
            with NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as temporary:
                temporary_path = Path(temporary.name)
                source.seek(0)
                copyfileobj(source, temporary)
        except BaseException:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

            raise

        return PurePosixPath(key).with_name(temporary_path.name).as_posix()

    def _move_file(self, source_key: str, destination_key: str) -> None:
        source = self._require_path(source_key)
        destination = self._require_path(destination_key)
        source.replace(destination)

    def _require_path(self, key: str) -> Path:
        path = self._path_for_key(key)

        if path is None:
            raise ValueError(f"Invalid media key: {key!r}")

        return path

    def _path_for_key(self, key: str) -> Path | None:
        if not key or any(character in key for character in ("\\", ":", "\0")):
            return None

        relative_path = PurePosixPath(key)

        if relative_path.is_absolute() or ".." in relative_path.parts or not relative_path.parts:
            return None

        root = self.root.resolve()
        path = root / relative_path

        if path.resolve().is_relative_to(root):
            return path

        return None
