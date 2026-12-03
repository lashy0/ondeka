from .exceptions import InvalidMediaError
from .types import IMAGE_FORMATS, IMAGE_MEDIA_TYPES
from .utils import MediaSource, validate_file_size


def image_suffix(file: MediaSource, max_size: int) -> str:
    """Validate a JPEG, PNG or WebP image and return its normalized suffix."""
    from PIL import Image

    validate_file_size(file, max_size)

    try:
        with Image.open(file, formats=list(IMAGE_FORMATS)) as image:
            image_format = IMAGE_FORMATS.get(image.format or "")
            pixel_limit = Image.MAX_IMAGE_PIXELS

            if pixel_limit is not None and image.width * image.height > pixel_limit:
                raise InvalidMediaError("Image dimensions are too large")

            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidMediaError("Expected a valid JPEG, PNG or WebP image") from exc

    if image_format is None:
        raise InvalidMediaError("Expected a valid JPEG, PNG or WebP image")

    _, suffixes = image_format

    return suffixes[0]


def image_media_type(suffix: str) -> str | None:
    """Return the MIME type for a supported image suffix."""
    return IMAGE_MEDIA_TYPES.get(suffix.lower())
