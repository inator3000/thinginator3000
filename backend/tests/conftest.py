import os
import shutil
import tempfile

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "thinginator-tests-only-secret-not-for-production")
os.environ.setdefault("BROWSER_SESSION_PUBLIC_ORIGIN", "https://app.example.test")
# The suite's members start with empty workspaces and make the classes they
# need (a "Server" of their own would collide with the starter one); the
# starter classes' own tests turn them on (test_starter_classes.py).
os.environ.setdefault("THING_STARTER_CLASSES", "0")
# The app's file store; each test that writes files gets its own (``file_store``).
os.environ.setdefault("THING_FILES_DIR", tempfile.mkdtemp(prefix="thing-files-tests-"))
# Each test process encrypts with a keyring of its own, never a deployment's.
os.environ["DATA_ENCRYPTION_KEYRING_FILE"] = os.path.join(
    tempfile.mkdtemp(prefix="thing-keyring-tests-"), "keyring.json"
)

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from inator_backend_kit import AsyncSessionBundle
from inator_backend_kit.secret_storage import initialize_keyring_file
from sqlalchemy import make_url

from app.secret_storage import STORAGE_FORMAT
from db.base import Base
from db.session import get_engine
from tests.databases import (
    build_sqlite_schema,
    database_bundle,
    refuse_non_scratch_database,
    store_sqlite_timestamps_like_postgresql,
)

pytest_plugins = ["inator_backend_kit.testing"]

refuse_non_scratch_database(os.environ["DATABASE_URL"])
initialize_keyring_file(Path(os.environ["DATA_ENCRYPTION_KEYRING_FILE"]), STORAGE_FORMAT)
store_sqlite_timestamps_like_postgresql()


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items) -> None:
    # The release gate's PostgreSQL leg selects ``-k postgresql``. A test
    # that takes a PostgreSQL database without that word in its name or
    # parameters would skip in the plain run and never be selected there.
    for item in items:
        if {"postgres_database", "postgres_schema_database", "postgres_url"} & set(
            getattr(item, "fixturenames", ())
        ):
            item.add_marker("postgresql")


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[dict]:
    """A file store, an archive directory and import limits of the test's own."""

    from inator_backend_kit import DiskSpaceGuard

    from app.infrastructure.file_store import DiskFileStore, get_file_store
    from app.infrastructure.import_archives import DiskImportArchives, get_import_archives
    from app.main import app
    from app.ports.imports import ImportLimits
    from app.transport.dependencies import get_import_limits

    mib = 1024 * 1024

    class Stats:
        f_bavail = 10_000 * mib
        f_frsize = 1

    guard = DiskSpaceGuard(tmp_path, 1 * mib, statvfs=lambda _path: Stats())
    store = DiskFileStore(tmp_path / "thing-files", guard)
    archives = DiskImportArchives(tmp_path / "thing-files" / ".imports", guard)
    limits = {
        "max_bytes": 64 * mib,
        "max_entries": 1000,
        "max_uncompressed_bytes": 256 * mib,
        "max_json_bytes": 16 * mib,
        "max_json_containers": 100_000,
        "max_things": 20_000,
    }
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_import_archives] = lambda: archives
    app.dependency_overrides[get_import_limits] = lambda: ImportLimits(**limits)
    try:
        yield {"store": store, "archives": archives, "limits": limits}
    finally:
        for provider in (get_file_store, get_import_archives, get_import_limits):
            app.dependency_overrides.pop(provider, None)


@pytest_asyncio.fixture(autouse=True)
async def _app_pool_per_test() -> AsyncIterator[None]:
    # Every test runs on its own event loop. A pooled connection opened on an
    # earlier test's loop fails on the next one ("Event loop is closed"), so
    # the app's engine starts each test with an empty pool. The engine object
    # stays: the app's dependencies hold its session factory.
    yield
    await get_engine().dispose()


@pytest.fixture(scope="session")
def postgres_schema_builder():
    """Thinginator's tables, built once per worker into the kit's template
    that every ``postgres_schema_database`` is a copy of."""

    # Imported here: a module-level import would load the kit's plugin before
    # pytest_plugins does, and pytest could no longer rewrite its asserts.
    from inator_backend_kit.testing import metadata_schema_builder

    import db.models  # noqa: F401  (every table on Base.metadata)

    return metadata_schema_builder(Base.metadata)


@pytest.fixture(scope="session")
def sqlite_schema_template(tmp_path_factory) -> Path:
    """An SQLite file with Thinginator's empty schema, built once per worker."""

    import db.models  # noqa: F401  (every table on Base.metadata)

    path = tmp_path_factory.mktemp("sqlite-schema") / "thing.db"
    build_sqlite_schema(path)
    return path


@pytest.fixture
def sqlite_schema_copy(sqlite_schema_template: Path, tmp_path: Path) -> str:
    """A test's own SQLite file with the empty schema: a copy of the template,
    which skips the ``CREATE TABLE`` run and its disk writes."""

    path = tmp_path / "thing.db"
    shutil.copyfile(sqlite_schema_template, path)
    return f"sqlite+aiosqlite:///{path}"


@pytest.fixture(params=["sqlite", "postgresql"])
def api_database_url(request) -> str:
    """Where ``api_database`` runs: a test's own SQLite file, then the kit's
    per-test PostgreSQL database (skipped without ``INATOR_TEST_POSTGRES_URL``),
    both already holding the empty schema. Sync, because the kit creates and
    drops that database with ``asyncio.run``."""

    if request.param == "postgresql":
        url = make_url(request.getfixturevalue("postgres_schema_database"))
        return url.set(drivername="postgresql+asyncpg").render_as_string(hide_password=False)
    return request.getfixturevalue("sqlite_schema_copy")


@pytest_asyncio.fixture
async def api_database(api_database_url: str) -> AsyncIterator[AsyncSessionBundle]:
    """An empty schema the app's routes run on for this test, SQLite and PostgreSQL."""

    async with database_bundle(api_database_url, build_schema=False) as bundle:
        yield bundle
