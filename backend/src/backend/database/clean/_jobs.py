"""What jobs_clean can do. The SQL is in this folder."""

from backend.database.connection import connect, query
from backend.models import CleanJob


def replace_clean(jobs: list[CleanJob]) -> None:
    """Swap in a freshly built jobs_clean, all at once."""
    rows = [
        (j.ats, j.org_name, j.role_id, j.title, j.posted, j.seen, j.url, j.places,
         j.workplace)
        for j in jobs
    ]  # fmt: skip
    with connect() as con, con.cursor() as cur:
        cur.execute(query("clean/clear"))
        cur.executemany(query("clean/insert"), rows)


def load_clean() -> list[CleanJob]:
    with connect() as con:
        rows = con.execute(query("clean/load")).fetchall()
    return [CleanJob(*row) for row in rows]


def delete_clean_for(org_name: str) -> int:
    """Delete one org's clean jobs, returning how many went. The org stays."""
    with connect() as con:
        return con.execute(query("clean/delete_org"), (org_name,)).rowcount
