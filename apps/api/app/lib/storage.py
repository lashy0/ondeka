from pathlib import Path, PurePosixPath


class MediaStorage:
    """Access local media files by keys relative to a shared root."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def find_file(self, key: str) -> Path | None:
        """Return an existing file inside the media root."""
        if not key or any(character in key for character in ("\\", ":", "\0")):
            return None

        relative_path = PurePosixPath(key)

        if relative_path.is_absolute() or ".." in relative_path.parts or not relative_path.parts:
            return None

        root = self.root.resolve()
        path = (root / relative_path).resolve()

        if path.is_relative_to(root) and path.is_file():
            return path

        return None
