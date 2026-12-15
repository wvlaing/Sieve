"""Everything that talks to Postgres. Use it as `from backend import database as db`."""

from backend.database.clean._jobs import delete_clean_for, load_clean, replace_clean
from backend.database.connection import (
    Result,
    connect,
    ensure_database,
    ensure_tables,
    run_sql,
)
from backend.database.filters._filters import (
    add_filter,
    load_filters,
    remove_filter,
    seed_filters,
)
from backend.database.orgs._orgs import (
    add_org,
    delete_org,
    export_orgs,
    load_orgs,
    pull_seconds,
    save_pull_seconds,
    seed_orgs,
    set_enabled,
)
from backend.database.raw._jobs import (
    count_raw,
    delete_raw_for,
    known_ids,
    load_raw,
    prune_older_than,
    raw_counts,
    save_raw,
)
from backend.database.settings._settings import load_settings, save_settings


def setup() -> bool:
    """Make sure the database and its tables are there, and fill a table that was
    just made with its starting data. True if the database itself was created."""
    created_database = ensure_database()
    created = ensure_tables()
    if "orgs" in created:
        seed_orgs()
    if "filters" in created:
        seed_filters()
    return created_database


__all__ = [
    "Result",
    "add_filter",
    "add_org",
    "connect",
    "count_raw",
    "delete_clean_for",
    "delete_org",
    "delete_raw_for",
    "ensure_database",
    "ensure_tables",
    "export_orgs",
    "known_ids",
    "load_clean",
    "load_filters",
    "load_orgs",
    "load_raw",
    "load_settings",
    "prune_older_than",
    "pull_seconds",
    "raw_counts",
    "remove_filter",
    "replace_clean",
    "run_sql",
    "save_pull_seconds",
    "save_raw",
    "save_settings",
    "seed_filters",
    "seed_orgs",
    "set_enabled",
    "setup",
]
