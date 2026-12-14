"""Connecting to Postgres, setting up the database, and loading the .sql files."""

from pathlib import Path
from typing import NamedTuple

import psycopg
from psycopg import sql

from backend.config import DB_CONNECT, DB_NAME

DB_DIR = Path(__file__).parent


def query(name: str) -> str:
    """The text of <name>.sql inside database/, e.g. query("raw/save")."""
    return (DB_DIR / f"{name}.sql").read_text(encoding="utf-8")


def connect(dbname: str = DB_NAME, **options) -> psycopg.Connection:
    """Use as `with connect() as con:`, which commits and closes. Times come back
    in UTC whatever the server's own clock is set to."""
    return psycopg.connect(
        dbname=dbname,
        connect_timeout=10,
        options="-c timezone=UTC",
        **DB_CONNECT,
        **options,
    )


def ensure_database() -> bool:
    """Connect, creating the database if it isn't there. True if it was created.
    This stays in Python: CREATE DATABASE can't take its name as a parameter."""
    try:
        connect().close()
        return False
    except psycopg.OperationalError as error:
        # Ask the server's built-in database whether ours exists.
        with connect("postgres", autocommit=True) as con:
            found = con.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,)
            ).fetchone()
            if found:
                raise error  # it exists, so the problem is something else
            con.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB_NAME)))
        return True


def ensure_tables() -> set[str]:
    """Create whatever is missing. Returns the names of the tables this call made,
    so setup() knows which ones to fill with their starting data."""
    with connect() as con:
        before = {name for (name,) in con.execute(query("existing"))}
        con.execute(query("tables"))
        after = {name for (name,) in con.execute(query("existing"))}
    return after - before


class Result(NamedTuple):
    """What one SQL statement gave back."""

    columns: list[str]  # empty when it returned no rows (INSERT, UPDATE, CREATE...)
    rows: list[tuple]
    rowcount: int  # rows returned or changed, -1 when that doesn't apply


def run_sql(text: str) -> list[Result]:
    """Run the statements in `text`, one Result each. They share one transaction, so
    if any fails none of them stick."""
    results: list[Result] = []
    with connect() as con:
        cur = con.execute(text)
        while True:
            if cur.description:
                columns = [col.name for col in cur.description]
                results.append(Result(columns, cur.fetchall(), cur.rowcount))
            else:
                results.append(Result([], [], cur.rowcount))
            if not cur.nextset():
                break
    return results
