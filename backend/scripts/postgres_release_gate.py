"""Exercise Thinginator migrations against disposable PostgreSQL databases.

The scenarios run on backend-kit's release-gate runner
(``inator_backend_kit.postgres_release_gate``), which drives the entrypoint,
checks where each database stands and drops the databases afterwards:

- ``fresh``: two migration entrypoints started together on an empty database
  both succeed (they serialise on the migration lock); the head schema is the
  one the application checks at every startup; migrating again changes
  nothing; ``alembic check`` finds no drift between the models and the schema.
- ``rollback`` (the transactional rollback fixture): a conflicting
  ``api_tokens`` table makes the initial migration fail at its last table.
  Every table it created before that must roll back with it, which the runner
  checks by comparing the revision and the whole schema before and after.
  With the conflict gone, a retry reaches the head with the fresh schema.
- ``ntfy_tokens``: an ntfy token stored in clear before
  ``0037_encrypted_ntfy_tokens`` is readable in the files of
  ``notification_settings``; after the deploy's migration no copy of it is
  left there, old row versions included. SQL and a dump see live rows only; a
  physical backup, a replica or a volume snapshot copies the files.

Then the suite's PostgreSQL leg runs.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

import psycopg2
import sqlalchemy as sa
from inator_backend_kit import (
    AssertRevision,
    CheckMigrations,
    ConcurrentEntrypoints,
    ExpectEntrypointFailure,
    PostgresReleaseGate,
    ReleaseScenario,
    RunEntrypoint,
    SameSchemaAs,
    SchemaSignature,
    Step,
    Upgrade,
    describe_schema_difference,
    release_gate_harness,
)

from app.secret_storage import KEYRING_ENV
from scripts.entrypoint import _assert_head_schema

BACKEND_ROOT = Path(__file__).resolve().parents[1]
# The entrypoint as a deploy job runs it: migrate, then stop.
MIGRATE_ONLY = ("--migrate-only",)
MIGRATION_ENVIRONMENT = {"AUTO_MIGRATE": "0", "MIGRATION_CONNECT_ATTEMPTS": "1"}
# The initial migration creates api_tokens last of all its tables.
CONFLICT = 'relation "api_tokens" already exists'
# The release before each account's ntfy token is encrypted, and a token
# no other byte sequence in the fixture matches.
BEFORE_NTFY_ENCRYPTION = "0036_notifications"
SEEDED_NTFY_TOKEN = "tk_release_gate_plaintext_7f3c9e1a5b2d4806"


def _execute(gate: PostgresReleaseGate, statement: str) -> Callable[[str], None]:
    def execute(database: str) -> None:
        connection = psycopg2.connect(gate.harness.dsn(database))
        try:
            # psycopg2's `with connection` commits; it does not close.
            with connection, connection.cursor() as cursor:
                cursor.execute(statement)
        finally:
            connection.close()

    return execute


def _seed_plaintext_ntfy_token(gate: PostgresReleaseGate) -> Callable[[str], None]:
    return _execute(
        gate,
        "WITH account AS ("
        " INSERT INTO users (id, username, password_hash, locale, is_admin)"
        " VALUES (gen_random_uuid(), 'ntfy-gate', 'x', 'en', false) RETURNING id)"
        " INSERT INTO notification_settings (user_id, ntfy_url, ntfy_token)"
        f" SELECT id, 'https://ntfy.sh/things', '{SEEDED_NTFY_TOKEN}' FROM account",
    )


def _ntfy_files_hold_seeded_token(gate: PostgresReleaseGate, database: str) -> bool:
    """Whether the seeded token can be read in the files of
    ``notification_settings``, its TOAST table or their indexes."""

    needle = SEEDED_NTFY_TOKEN.encode()
    connection = psycopg2.connect(gate.harness.dsn(database))
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            # The gate's role is the server's superuser, which may read them.
            cursor.execute("CHECKPOINT")
            cursor.execute(
                """SELECT pg_relation_filepath(relation.oid)
                   FROM pg_class AS settings
                   JOIN pg_class AS relation
                     ON relation.oid = settings.oid
                     OR relation.oid = settings.reltoastrelid
                     OR relation.oid IN (
                            SELECT indexrelid FROM pg_index
                            WHERE indrelid IN (settings.oid, settings.reltoastrelid)
                        )
                   WHERE settings.oid = 'notification_settings'::regclass"""
            )
            for (path,) in cursor.fetchall():
                # A fixture this small fits the first segment of each file.
                cursor.execute("SELECT pg_read_binary_file(%s)", (path,))
                if needle in bytes(cursor.fetchone()[0]):
                    return True
    finally:
        connection.close()
    return False


def _require_ntfy_files(gate: PostgresReleaseGate, *, readable: bool) -> Step:
    def check(database: str) -> None:
        if _ntfy_files_hold_seeded_token(gate, database) != readable:
            raise RuntimeError(
                "the files of notification_settings hold no seeded token before 0037"
                if readable
                else "an ntfy token is still readable in the files of notification_settings"
                " after 0037"
            )

    return Step(
        "the seeded ntfy token is readable in the files of notification_settings"
        if readable
        else "no copy of the ntfy token is left in the files of notification_settings,"
        " old row versions included",
        check,
    )


def _verify_head_schema(gate: PostgresReleaseGate) -> Callable[[str], None]:
    def verify(database: str) -> None:
        url = gate.harness.database_url_for(database, drivername="postgresql+psycopg2")
        engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
        try:
            with engine.connect() as connection:
                _assert_head_schema(connection, gate.revisions().head)
        finally:
            engine.dispose()

    return verify


class _SchemaUnchanged:
    """Record the schema; after the steps in between it must be the same."""

    def __init__(self, gate: PostgresReleaseGate) -> None:
        self._gate = gate
        self._recorded: dict[str, SchemaSignature] = {}

    def record(self, database: str) -> None:
        self._recorded[database] = self._gate.schema_signature(database)

    def compare(self, database: str) -> None:
        recorded, current = self._recorded[database], self._gate.schema_signature(database)
        if current != recorded:
            difference = describe_schema_difference(
                recorded, current, "the first migration", "the repeated one"
            )
            raise RuntimeError(
                "Repeated fresh migration changed the head schema:\n"
                + (difference or "the same rows in another order")
            )


def _scenarios(
    gate: PostgresReleaseGate, environment: Mapping[str, str]
) -> tuple[ReleaseScenario, ...]:
    head_schema = Step("head schema matches the runtime metadata", _verify_head_schema(gate))
    repeated = _SchemaUnchanged(gate)
    return (
        ReleaseScenario(
            "fresh",
            (
                ConcurrentEntrypoints(arguments=MIGRATE_ONLY, environment=environment),
                AssertRevision("head"),
                head_schema,
                Step("record the head schema", repeated.record),
                RunEntrypoint(MIGRATE_ONLY, environment=environment),
                Step("a repeated migration changed nothing", repeated.compare),
                CheckMigrations(),
            ),
        ),
        ReleaseScenario(
            "rollback",
            (
                Step(
                    "take the api_tokens table name",
                    _execute(gate, "CREATE TABLE api_tokens (id text PRIMARY KEY)"),
                ),
                ExpectEntrypointFailure(
                    reason=CONFLICT,
                    arguments=MIGRATE_ONLY,
                    environment=environment,
                ),
                Step("drop the conflicting table", _execute(gate, "DROP TABLE api_tokens")),
                RunEntrypoint(MIGRATE_ONLY, environment=environment),
                AssertRevision("head"),
                head_schema,
                SameSchemaAs("fresh"),
            ),
        ),
        ReleaseScenario(
            "ntfy_tokens",
            (
                Upgrade(BEFORE_NTFY_ENCRYPTION),
                Step("store an ntfy token in clear", _seed_plaintext_ntfy_token(gate)),
                _require_ntfy_files(gate, readable=True),
                RunEntrypoint(MIGRATE_ONLY, environment=environment),
                AssertRevision("head"),
                _require_ntfy_files(gate, readable=False),
            ),
        ),
    )


def _run_postgres_test_leg(server_url: str) -> None:
    """The suite's PostgreSQL leg: each test that takes the ``session``
    fixture runs once more, on a database the kit creates and drops for it.
    No two tests share a database, so the leg runs on eight xdist workers,
    one per vCPU of the build runner: with each database a copy of a schema
    template, the leg is bound by the tests' own work, and eight workers took
    it from 247 s to 136 s on eight CPUs (16 to 19 connections at most)."""

    test_url = sa.make_url(server_url).set(drivername="postgresql+asyncpg")
    environment = {name: value for name, value in os.environ.items() if name != "DATABASE_URL"}
    environment["INATOR_TEST_POSTGRES_URL"] = test_url.render_as_string(hide_password=False)
    environment["INATOR_TEST_POSTGRES_REQUIRED"] = "1"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-n",
            "8",
            "-k",
            "postgresql",
        ],
        cwd=BACKEND_ROOT,
        env=environment,
        check=True,
    )


def release_gate(environ: Mapping[str, str]) -> PostgresReleaseGate:
    """The gate on the ``DATABASE_URL`` server; the kit's harness refuses any
    server, credentials or database name that is not a disposable release one."""

    harness = release_gate_harness(
        backend_root=BACKEND_ROOT,
        namespace="thing",
        purposes=("fresh", "rollback", "ntfy_tokens"),
        connection_factory=psycopg2.connect,
        environ=environ,
    )
    # The kit's default, as in the entrypoint: a rehearsal database that
    # folds ASCII letters only is refused, not migrated.
    return PostgresReleaseGate(harness)


def main(environ: Mapping[str, str] | None = None) -> None:
    source = os.environ if environ is None else environ
    gate = release_gate(source)
    # The migrations provision the keyring as a deploy's do: one file for
    # every database of the gate, in a directory of its own.
    keyring = Path(tempfile.mkdtemp(prefix="thing-release-keyring-")) / "keyring.json"
    environment = {**MIGRATION_ENVIRONMENT, KEYRING_ENV: str(keyring)}
    report = gate.run(_scenarios(gate, environment))
    _run_postgres_test_leg(source["DATABASE_URL"])
    print(
        "PostgreSQL release gate passed: concurrent, idempotent, retried and rolled-back "
        f"migrations reached {report.head}; the test suite's PostgreSQL leg passed"
    )


if __name__ == "__main__":
    main()
