from hashlib import file_digest
from io import SEEK_END, BufferedReader, BytesIO
from tempfile import SpooledTemporaryFile

from .exceptions import InvalidMediaError, MediaTooLargeError

type MediaSource = BufferedReader | BytesIO | SpooledTemporaryFile[bytes]


def get_file_size(file: MediaSource) -> int:
    """Return the file size in bytes and preserve the current position."""
    position = file.tell()
    size = file.seek(0, SEEK_END)
    file.seek(position)

    return size


def validate_file_size(file: MediaSource, max_size: int) -> int:
    """Return the file size or raise the corresponding upload error."""
    size = get_file_size(file)

    if size == 0:
        raise InvalidMediaError("The uploaded file is empty")

    if size > max_size:
        raise MediaTooLargeError(f"File exceeds the {max_size} byte limit")

    return size


def hash_file(file: MediaSource) -> str:
    """Return the SHA-256 digest of the entire file and rewind it."""
    file.seek(0)
    digest = file_digest(file, "sha256").hexdigest()
    file.seek(0)

    return digest
