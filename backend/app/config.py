from __future__ import annotations

import os

from dotenv import load_dotenv
from inator_backend_kit.env import env_bool, env_int

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]
STATIC_DIR = os.getenv("STATIC_DIR", "/app/static")
CORS_ORIGINS = [
    origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()
]


# Thinginator's defaults for the kit's DB_POOL_SIZE, DB_MAX_OVERFLOW,
# DB_STATEMENT_TIMEOUT_SECONDS and DB_IDLE_IN_TRANSACTION_TIMEOUT_SECONDS
# (db/session.py); the environment overrides each. The application's pool
# (Alembic builds its own engine): one household's requests are short, so
# five connections plus five on demand are plenty, half a minute bounds any
# statement and a minute idle inside a transaction leaves room as well.
DB_ENGINE_DEFAULTS = {
    "pool_size": 5,
    "max_overflow": 5,
    "statement_timeout_seconds": 30,
    "idle_in_transaction_session_timeout_seconds": 60,
}

# Every THING_ number and yes/no is read by the kit's checked readers: a value
# the app cannot use stops the start with an error naming the variable.

# A workspace being created gets a few classes to start with (Phone, Server,
# …; app/application/classes/starter.py); 0 turns that off.
THING_STARTER_CLASSES = env_bool("THING_STARTER_CLASSES", True)

# Photos and documents of Things. The directory is the Compose bind mount
# (``THING_FILES_HOST_DIR`` on the host); paths below it come from generated
# ids only. The free-space reserve is the kit's ``DISK_RESERVE_BYTES``.
MiB = 1024 * 1024
THING_FILES_DIR = os.getenv("THING_FILES_DIR", "/app/thing-files")
THING_FILE_MAX_BYTES = env_int("THING_FILE_MAX_BYTES", 25 * MiB, minimum=1)
THING_PHOTOS_MAX = env_int("THING_PHOTOS_MAX", 20, minimum=0)
THING_DOCUMENTS_MAX = env_int("THING_DOCUMENTS_MAX", 50, minimum=0)

# Imports (Homebox's collection export ZIP). The upload is streamed to disk
# below the file store, so it shares the store's free-space reserve; the
# archive's own limits keep a hostile ZIP from expanding without bound.
GiB = 1024 * MiB
THING_IMPORT_MAX_BYTES = env_int("THING_IMPORT_MAX_BYTES", GiB, minimum=1)
THING_IMPORT_MAX_ENTRIES = env_int("THING_IMPORT_MAX_ENTRIES", 50000, minimum=1)
THING_IMPORT_MAX_UNCOMPRESSED_BYTES = env_int(
    "THING_IMPORT_MAX_UNCOMPRESSED_BYTES", 4 * GiB, minimum=1
)
# The export's JSON files are parsed whole: their budget bounds the parse's
# memory (docs/reference/import-export.md). An own export of 20,000 Things with
# four history entries each is 20 MiB and 440,000 containers, and reading it
# takes 250 MiB; the worst file these let in takes 430 MiB of the container's 1 GiB.
THING_IMPORT_MAX_JSON_BYTES = env_int("THING_IMPORT_MAX_JSON_BYTES", 32 * MiB, minimum=1)
THING_IMPORT_MAX_JSON_CONTAINERS = env_int("THING_IMPORT_MAX_JSON_CONTAINERS", 750000, minimum=1)
THING_IMPORT_MAX_THINGS = env_int("THING_IMPORT_MAX_THINGS", 20000, minimum=1)

# The JSON an export prepares at most (docs/reference/import-export.md): it is held in memory,
# one export at a time, until it is compressed. Files are streamed, so they
# do not count; nor do the import's limits, so an export of more than one
# import reads is still written.
THING_EXPORT_MAX_JSON_BYTES = env_int("THING_EXPORT_MAX_JSON_BYTES", 64 * MiB, minimum=1)

# Exports each client may start per minute (docs/reference/import-export.md).
THING_EXPORT_RATE_PER_MINUTE = env_int("THING_EXPORT_RATE_PER_MINUTE", 6, minimum=1)

# Requests a minute one client may make to public list links: the list read
# (where a token would be guessed) and, apart, its covers (a long list's page
# loads up to 500 at once). The token is the only credential there.
THING_PUBLIC_LIST_RATE_PER_MINUTE = env_int("THING_PUBLIC_LIST_RATE_PER_MINUTE", 60, minimum=1)
THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE = env_int(
    "THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE", 1200, minimum=1
)
# Reserving and un-reserving on a public link, per client: a write anyone can send.
THING_PUBLIC_RESERVE_RATE_PER_MINUTE = env_int(
    "THING_PUBLIC_RESERVE_RATE_PER_MINUTE", 10, minimum=1
)
# The most Things of one list a visitor's key reserves (a soft cap: a new key starts again).
THING_PUBLIC_RESERVE_MAX_PER_VISITOR = env_int(
    "THING_PUBLIC_RESERVE_MAX_PER_VISITOR", 10, minimum=1
)
# Recovery codes that match nothing, per client and list a minute: past it,
# that client's codes on the list are refused until the minute is over.
THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE = env_int(
    "THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE", 10, minimum=1
)
# Codes restored that match nothing on a list a minute, from all clients:
# past it, the list's restores are refused until the minute is over.
THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE = env_int(
    "THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE", 100, minimum=1
)

# A public demo (docs/demo.md): off unless THING_DEMO=1. On, the
# server refuses uploads and the shared account's own settings (password,
# email, invites, API tokens, deleting a workspace), delivers notifications
# to the inbox only, and every page says the data is reset every
# THING_DEMO_RESET_MINUTES (60), counted from midnight UTC, which is when the
# operator's scheduler runs ``scripts.demo_reset``.
_DEMO = os.getenv("THING_DEMO", "")
if _DEMO not in ("", "0", "1"):
    raise RuntimeError(f"THING_DEMO must be 1 (a public demo) or 0, not {_DEMO!r}")
THING_DEMO = _DEMO == "1"
THING_DEMO_RESET_MINUTES = env_int("THING_DEMO_RESET_MINUTES", 60)
if not 0 < THING_DEMO_RESET_MINUTES <= 1440 or 1440 % THING_DEMO_RESET_MINUTES:
    raise RuntimeError(
        "THING_DEMO_RESET_MINUTES must divide a day (60, 30, 120, …): "
        f"{THING_DEMO_RESET_MINUTES} does not"
    )
# The shared account the demo's sign-in page offers. Public on purpose.
THING_DEMO_USERNAME = "demo"
THING_DEMO_PASSWORD = "thinginator3000"
