"""Supported media codecs and formats."""

from enum import StrEnum


class AudioCodec(StrEnum):
    """Supported audio codecs."""

    FLAC = "flac"
    MP3 = "mp3"
    AAC = "aac"
    ALAC = "alac"
    OPUS = "opus"
    VORBIS = "vorbis"


AUDIO_FORMATS = {
    "aac": (AudioCodec.AAC, ".m4a"),
    "alac": (AudioCodec.ALAC, ".m4a"),
    "flac": (AudioCodec.FLAC, ".flac"),
    "mp3": (AudioCodec.MP3, ".mp3"),
    "ogg": (AudioCodec.VORBIS, ".ogg"),
    "opus": (AudioCodec.OPUS, ".opus"),
}
AUDIO_SUFFIXES = dict(AUDIO_FORMATS.values())

IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", (".jpg", ".jpeg")),
    "PNG": ("image/png", (".png",)),
    "WEBP": ("image/webp", (".webp",)),
}
IMAGE_MEDIA_TYPES = {
    suffix: media_type for media_type, suffixes in IMAGE_FORMATS.values() for suffix in suffixes
}
