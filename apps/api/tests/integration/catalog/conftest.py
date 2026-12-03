from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession


@pytest.fixture(autouse=True)
def clean_catalog(db_cleanup: None) -> None:
    """Enable database cleanup for catalog tests."""
    _ = db_cleanup


@pytest.fixture(autouse=True)
def media_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the application at a fresh media directory for each test."""
    monkeypatch.setenv("ONDEKA_MEDIA__DIRECTORY", str(tmp_path))

    return tmp_path


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Provide a session for preparing catalog data and checking database state."""
    async with AsyncSession(db_engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture
def mp3_bytes() -> bytes:
    """Read the sample MP3 with a title and an ordered artist list."""
    resources = Path(__file__).resolve().parents[2] / "rsrc"

    return (resources / "audio" / "bing_bong.mp3").read_bytes()


@pytest.fixture
def cover_bytes() -> bytes:
    """Create a small PNG cover for upload tests."""
    with BytesIO() as file, Image.new("RGB", (8, 8), color="navy") as image:
        image.save(file, format="PNG")

        return file.getvalue()
