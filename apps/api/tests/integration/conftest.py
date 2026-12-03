from collections.abc import AsyncIterator, Iterator

import pytest
from advanced_alchemy.alembic.commands import AlembicCommands
from advanced_alchemy.base import metadata_registry
from httpx import AsyncClient
from litestar import Litestar
from litestar.testing import AsyncTestClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.server.asgi import create_app
from app.settings import get_settings
from app.settings.database import DatabaseSettings


@pytest.fixture(scope="session")
def migrated_database(postgres_url: str) -> str:
    """Apply the application migrations to the shared test database."""
    config = DatabaseSettings(url=SecretStr(postgres_url)).get_config()
    AlembicCommands(config).upgrade()

    return postgres_url


@pytest.fixture(scope="session")
async def db_engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    """Connect test fixtures to the migrated database."""
    engine = create_async_engine(migrated_database)

    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_cleanup(db_engine: AsyncEngine) -> AsyncIterator[None]:
    """Clear application tables after each test that uses this fixture."""
    yield

    metadata = metadata_registry.get()

    async with db_engine.begin() as connection:
        for table in reversed(metadata.sorted_tables):
            await connection.execute(table.delete())


@pytest.fixture
async def client(app: Litestar) -> AsyncIterator[AsyncClient]:
    async with AsyncTestClient(app=app) as client:
        yield client


@pytest.fixture
def app(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Litestar]:
    try:
        with monkeypatch.context() as env:
            env.setenv("ONDEKA_DATABASE__URL", postgres_url)
            get_settings.cache_clear()
            app = create_app()

            yield app
    finally:
        get_settings.cache_clear()
