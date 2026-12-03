from dataclasses import dataclass
from math import isfinite

from .exceptions import InvalidMediaError
from .types import AUDIO_FORMATS, AUDIO_SUFFIXES, AudioCodec
from .utils import MediaSource


@dataclass(frozen=True, slots=True)
class AudioMetadata:
    """Metadata read directly from the audio file."""

    title: str | None
    codec: AudioCodec
    duration_ms: int
    artists: tuple[str, ...] = ()

    @property
    def suffix(self) -> str:
        """Return the normalized extension for this codec."""
        return AUDIO_SUFFIXES[self.codec]


def read_audio(file: MediaSource) -> AudioMetadata:
    """Read the title, artists, codec and duration of supported audio."""
    from mediafile import MediaFile, UnreadableFileError

    try:
        file.seek(0)
        audio = MediaFile(file)
        audio_format = AUDIO_FORMATS.get(audio.type)
        milliseconds = audio.length * 1000
        title = audio.title
        artists = []

        for tag in audio.artists or ():
            name = tag.replace("\0", "").strip()

            if name:
                artists.append(name)

        if not artists:
            artist = (audio.artist or "").replace("\0", "").strip()

            if artist:
                artists.append(artist)
    except (UnreadableFileError, OSError, ValueError) as exc:
        raise InvalidMediaError("Unreadable audio file") from exc

    if audio_format is None:
        raise InvalidMediaError("Unsupported audio format")

    duration_ms = round(milliseconds) if isfinite(milliseconds) else 0

    if duration_ms <= 0:
        raise InvalidMediaError("Invalid audio duration")

    codec, _ = audio_format

    return AudioMetadata(
        title=title,
        codec=codec,
        duration_ms=duration_ms,
        artists=tuple(dict.fromkeys(artists)),
    )
