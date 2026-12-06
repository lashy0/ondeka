from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from advanced_alchemy.base import DefaultBase, UUIDAuditBase
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.lib.media.types import AudioCodec

if TYPE_CHECKING:
    from ._artist import Artist
    from ._release import Release


class TrackStatus(StrEnum):
    """Whether a track is available in the catalog."""

    PENDING = "pending"
    READY = "ready"


class Track(UUIDAuditBase):
    """A catalog entry with a single audio source and an optional release."""

    __tablename__ = "track"
    __table_args__ = (
        CheckConstraint(
            "disc_number > 0",
            name="disc_number_positive",
        ),
        CheckConstraint(
            "track_number > 0",
            name="track_number_positive",
        ),
        CheckConstraint(
            "length(trim(title)) > 0",
            name="title_nonblank",
        ),
        CheckConstraint(
            "length(trim(cover_storage_key)) > 0",
            name="cover_storage_key_nonblank",
        ),
        CheckConstraint(
            "length(trim(storage_key)) > 0",
            name="storage_key_nonblank",
        ),
        CheckConstraint(
            "duration_ms > 0",
            name="duration_ms_positive",
        ),
        CheckConstraint(
            "size_bytes > 0",
            name="size_bytes_positive",
        ),
        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="sha256_format",
        ),
    )

    title: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[TrackStatus] = mapped_column(
        Enum(
            TrackStatus,
            name="track_status",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
            native_enum=False,
            create_constraint=True,
        ),
        server_default=TrackStatus.READY,
        nullable=False,
    )
    release_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("release.id", ondelete="SET NULL"),
        index=True,
    )
    disc_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    track_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cover_storage_key: Mapped[str | None] = mapped_column(String, nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String, unique=True)
    codec: Mapped[AudioCodec | None] = mapped_column(
        Enum(
            AudioCodec,
            name="audio_codec",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
            native_enum=False,
            create_constraint=True,
        )
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64), unique=True)

    release: Mapped[Release | None] = relationship(
        back_populates="tracks",
        lazy="raise",
    )
    artist_credits: Mapped[list[TrackArtist]] = relationship(
        back_populates="track",
        cascade="save-update, merge, delete, delete-orphan",
        lazy="raise",
        order_by="TrackArtist.position",
        passive_deletes=True,
    )


class TrackArtist(DefaultBase):
    """An artist's position in a track's ordered credits."""

    __tablename__ = "track_artist"
    __table_args__ = (
        CheckConstraint(
            "position > 0",
            name="position_positive",
        ),
        UniqueConstraint("track_id", "position"),
    )

    track_id: Mapped[UUID] = mapped_column(
        ForeignKey("track.id", ondelete="CASCADE"),
        primary_key=True,
    )
    artist_id: Mapped[UUID] = mapped_column(
        ForeignKey("artist.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    track: Mapped[Track] = relationship(
        back_populates="artist_credits",
        lazy="raise",
    )
    artist: Mapped[Artist] = relationship(
        back_populates="track_credits",
        lazy="raise",
    )
