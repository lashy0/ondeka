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
        path = self._path_for_key(key)

        if path is None:
            raise ValueError(f"Invalid media key: {key!r}")

        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None

        try:
            with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                source.seek(0)
                copyfileobj(source, temporary)

            temporary_path.replace(path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def delete_file(self, key: str) -> None:
        """Remove a file at the key if it exists."""
        path = self._path_for_key(key)

        if path is not None and path.is_file():
            path.unlink(missing_ok=True)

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
