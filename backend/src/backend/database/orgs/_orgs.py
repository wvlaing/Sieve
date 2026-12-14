"""The orgs we pull from, kept in the orgs table. The SQL is in this folder."""

from pathlib import Path

from backend.database.connection import connect, query
from backend.models import Org


def load_orgs(only_enabled: bool = False) -> list[Org]:
    with connect() as con:
        rows = con.execute(query("orgs/load")).fetchall()
    return [
        Org(name=name, ats=ats, uri=uri, enabled=enabled)
        for name, ats, uri, enabled in rows
        if enabled or not only_enabled
    ]


def seed_orgs(missing_only: bool = False) -> None:
    """Fill an empty orgs table with the starting list (see seed.sql). With
    `missing_only`, a table that has orgs gets any starting ones it lacks."""
    with connect() as con:
        if not missing_only and con.execute(query("orgs/any")).fetchone():
            return
        con.execute(query("orgs/seed"))


def add_org(org: Org) -> None:
    with connect() as con:
        con.execute(
            query("orgs/add"), (org["name"], org["ats"], org["uri"], org["enabled"])
        )


def set_enabled(name: str, enabled: bool) -> bool:
    """Show or hide an org. False if there is no such org."""
    with connect() as con:
        return con.execute(query("orgs/set_enabled"), (enabled, name)).rowcount > 0


def delete_org(name: str) -> bool:
    """The org, its filters and all its jobs. False if there is no such org."""
    with connect() as con:
        return con.execute(query("orgs/delete"), {"name": name}).fetchone()[0] > 0


def pull_seconds() -> dict[str, float]:
    """{org name: how long its last pull took}"""
    with connect() as con:
        return dict(con.execute(query("orgs/seconds")).fetchall())


def save_pull_seconds(seconds: dict[str, float]) -> None:
    with connect() as con, con.cursor() as cur:
        cur.executemany(
            query("orgs/save_seconds"), [(s, name) for name, s in seconds.items()]
        )


def export_orgs(path: Path | None = None) -> None:
    """Print the orgs, or write them to `path`. Only a view: nothing reads it back,
    so change orgs in the database."""
    orgs = load_orgs()
    name_width = max((len(o["name"]) for o in orgs), default=0)
    ats_width = max((len(o["ats"]) for o in orgs), default=0)
    text = "\n".join(
        f"{o['name']:<{name_width}}  {o['ats']:<{ats_width}}  {o['uri']}"
        + ("" if o["enabled"] else "  (hidden)")
        for o in orgs
    )
    if path is None:
        print(text)
    else:
        path.write_text(text + "\n", encoding="utf-8")
