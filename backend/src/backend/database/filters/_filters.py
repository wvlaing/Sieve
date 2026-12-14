"""The filters table. The SQL is in this folder."""

from backend.database.connection import connect, query


def load_filters() -> list[tuple[str, str, str]]:
    """[(applies_to, kind, keyword), ...]. applies_to '' is every company."""
    with connect() as con:
        return con.execute(query("filters/load")).fetchall()


def add_filter(applies_to: str, kind: str, keyword: str) -> bool:
    """False if it was already there."""
    with connect() as con:
        return (
            con.execute(query("filters/add"), (applies_to, kind, keyword)).fetchone()
            is not None
        )


def remove_filter(applies_to: str, kind: str, keyword: str) -> bool:
    """False if it was not there."""
    with connect() as con:
        return (
            con.execute(query("filters/remove"), (applies_to, kind, keyword)).rowcount
            > 0
        )


def seed_filters() -> None:
    """Add the starting filters (see seed.sql). Existing ones are left alone."""
    with connect() as con:
        con.execute(query("filters/seed"))
