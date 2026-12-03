from pathlib import Path

from pydantic import BaseModel, PositiveInt, field_validator

from .constants import PROJECT_ROOT


class MediaSettings(BaseModel):
    """Media storage directory and per-file import limits."""

    directory: Path = PROJECT_ROOT / "data"
    max_audio_size_mib: PositiveInt = 512
    max_cover_size_mib: PositiveInt = 5

    @field_validator("directory")
    @classmethod
    def resolve_directory(cls, directory: Path) -> Path:
        """Interpret relative media paths from the project root."""
        return PROJECT_ROOT / directory

    @property
    def max_audio_size_bytes(self) -> int:
        """Return the configured audio upload limit in bytes."""
        return self.max_audio_size_mib * 1024**2

    @property
    def max_cover_size_bytes(self) -> int:
        """Return the configured cover upload limit in bytes."""
        return self.max_cover_size_mib * 1024**2
