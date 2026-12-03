"""Errors raised while validating media files."""


class InvalidMediaError(ValueError):
    """The file is invalid or uses an unsupported media format."""


class MediaTooLargeError(ValueError):
    """The uploaded file exceeds the configured limit."""
