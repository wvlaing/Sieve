"""The page's settings, kept in the settings table. The SQL is in this folder."""

from backend.database.connection import connect, query


def load_settings() -> dict[str, str]:
    """{setting: value} for the settings that have been saved."""
    with connect() as con:
        return dict(con.execute(query("settings/load")).fetchall())


def save_settings(values: dict[str, str]) -> None:
    with connect() as con, con.cursor() as cur:
        cur.executemany(query("settings/save"), list(values.items()))
