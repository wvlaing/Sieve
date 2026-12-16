from collections.abc import Set

import httpx

from backend.adapters._base import Adapter, board_name
from backend.models import RawJob
from backend.utils import net
from backend.utils.dates import parse_epoch_ms

BASE_URL = "https://api.lever.co/v0/postings"


class Lever(Adapter):
    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        """The whole posting list in one request. Lever returns a bare list, not
        {"jobs": [...]}. `workplaceType` is onsite / remote / hybrid / unspecified;
        clean.py reads "unspecified" as unknown."""
        r = await net.get(client, f"{BASE_URL}/{board_name(self.org['uri'], 'lever')}")
        jobs: list[RawJob] = []
        for raw in r.json():
            if not raw.get("isListed", True):
                continue
            cats = raw.get("categories") or {}
            jobs.append(
                self.job(
                    raw["id"],
                    raw["text"],
                    raw.get("hostedUrl"),
                    [cats.get("location"), *(cats.get("allLocations") or [])],
                    parse_epoch_ms(raw.get("createdAt")),
                    workplace=raw.get("workplaceType") or "",
                )
            )
        return jobs
