"""Move the audio source and its SHA-256 onto the track."""

from hashlib import file_digest

import sqlalchemy as sa
from advanced_alchemy import types as aa_types
from alembic import op

from app.lib.storage import MediaStorage
from app.settings import get_settings

revision = "4ef2d389d1a7"
down_revision = "590b8fe7fa66"
branch_labels = None
depends_on = None

_CODEC = sa.String(6)
_CODEC_VALUES = "codec IN ('flac', 'mp3', 'aac', 'alac', 'opus', 'vorbis')"


def upgrade() -> None:
    """Copy existing audio metadata and hash the files before dropping audio_file."""
    if op.get_context().as_sql:
        raise RuntimeError("This migration must run online to hash existing audio files.")

    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE audio_file IN ACCESS EXCLUSIVE MODE"))
    multiple_files = connection.scalar(
        sa.text("SELECT track_id FROM audio_file GROUP BY track_id HAVING count(*) > 1 LIMIT 1")
    )

    if multiple_files is not None:
        raise RuntimeError(
            f"Track {multiple_files} has multiple audio files. Keep one before migrating."
        )

    op.add_column("track", sa.Column("storage_key", sa.String()))
    op.add_column("track", sa.Column("codec", _CODEC))
    op.add_column("track", sa.Column("duration_ms", sa.Integer()))
    op.add_column("track", sa.Column("size_bytes", sa.BigInteger()))
    op.add_column("track", sa.Column("sha256", sa.String(64)))
    _copy_audio_sources(connection)

    op.create_unique_constraint(op.f("uq_track_storage_key"), "track", ["storage_key"])
    op.create_unique_constraint(op.f("uq_track_sha256"), "track", ["sha256"])
    op.create_check_constraint(op.f("ck_track_audio_codec"), "track", _CODEC_VALUES)
    op.create_check_constraint(
        op.f("ck_track_storage_key_nonblank"), "track", "length(trim(storage_key)) > 0"
    )
    op.create_check_constraint(op.f("ck_track_duration_ms_positive"), "track", "duration_ms > 0")
    op.create_check_constraint(op.f("ck_track_size_bytes_positive"), "track", "size_bytes > 0")
    op.create_check_constraint(op.f("ck_track_sha256_format"), "track", "sha256 ~ '^[0-9a-f]{64}$'")
    op.drop_table("audio_file")


def _copy_audio_sources(connection: sa.Connection) -> None:
    rows = (
        connection.execute(
            sa.text("SELECT track_id, storage_key, codec, duration_ms, size_bytes FROM audio_file")
        )
        .mappings()
        .all()
    )

    if not rows:
        return

    storage = MediaStorage(get_settings().media.directory)
    tracks_by_hash = {}
    update = sa.text(
        """UPDATE track SET storage_key = :storage_key, codec = :codec,
           duration_ms = :duration_ms, size_bytes = :size_bytes, sha256 = :sha256
           WHERE id = :track_id"""
    )

    for row in rows:
        path = storage.find_file(row["storage_key"])

        if path is None:
            raise RuntimeError(
                f"Cannot find audio file {row['storage_key']!r} in the media directory."
            )

        with path.open("rb") as source:
            sha256 = file_digest(source, "sha256").hexdigest()

        track_id = row["track_id"]
        existing_id = tracks_by_hash.get(sha256)

        if existing_id is not None:
            raise RuntimeError(
                f"Tracks {existing_id} and {track_id} refer to identical audio files."
            )

        tracks_by_hash[sha256] = track_id
        connection.execute(update, {**row, "sha256": sha256})


def downgrade() -> None:
    """Restore the former audio_file table with one row per track with audio."""
    op.create_table(
        "audio_file",
        sa.Column("id", aa_types.GUID(length=16), nullable=False),
        sa.Column("track_id", aa_types.GUID(length=16), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("container", sa.String()),
        sa.Column("codec", _CODEC, nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sa_orm_sentinel", sa.Integer()),
        sa.Column("created_at", aa_types.DateTimeUTC(timezone=True), nullable=False),
        sa.Column("updated_at", aa_types.DateTimeUTC(timezone=True), nullable=False),
        sa.CheckConstraint(_CODEC_VALUES, name=op.f("ck_audio_file_audio_codec")),
        sa.CheckConstraint("duration_ms > 0", name=op.f("ck_audio_file_duration_ms_positive")),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_audio_file_size_bytes_positive")),
        sa.CheckConstraint(
            "length(trim(storage_key)) > 0", name=op.f("ck_audio_file_storage_key_nonblank")
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["track.id"],
            name=op.f("fk_audio_file_track_id_track"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_file")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_audio_file_storage_key")),
    )
    op.create_index(op.f("ix_audio_file_track_id"), "audio_file", ["track_id"])
    op.execute(
        """INSERT INTO audio_file
           (id, track_id, storage_key, codec, duration_ms, size_bytes, created_at, updated_at)
           SELECT id, id, storage_key, codec, duration_ms, size_bytes, created_at, updated_at
           FROM track WHERE storage_key IS NOT NULL"""
    )

    for column in ("sha256", "size_bytes", "duration_ms", "codec", "storage_key"):
        op.drop_column("track", column)
