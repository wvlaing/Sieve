from collections.abc import Set
from urllib.parse import urlparse

import httpx

from backend.adapters._base import Adapter
from backend.models import RawJob
from backend.utils import net
from backend.utils.dates import parse_posted

BASE_URL = "https://api.ashbyhq.com/posting-api/job-board"


def board_name(uri: str) -> str:
    """'https://jobs.ashbyhq.com/ramp' -> 'ramp' (a bare 'ramp' works too)."""
    name = urlparse(uri).path.strip("/").split("/")[0]
    if not name:
        raise ValueError(f"no Ashby board name in {uri!r}")
    return name


class Ashby(Adapter):
    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        r: httpx.Response = await net.get(
            client, f"{BASE_URL}/{board_name(self.org['uri'])}"
        )
        return [
            self.job(
                raw["id"],
                raw["title"],
                raw.get("jobUrl"),
                [
                    raw.get("location"),
                    *(s["location"] for s in raw.get("secondaryLocations") or []),
                ],
                parse_posted(raw.get("publishedAt")),
                workplace=raw.get("workplaceType") or "",
            )
            for raw in r.json()["jobs"]
            if raw.get("isListed", True)
        ]
