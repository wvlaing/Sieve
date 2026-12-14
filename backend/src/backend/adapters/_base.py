import asyncio
import re
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterable, Set
from datetime import date, datetime
from urllib.parse import urlparse

import httpx

from backend import config
from backend.models import Org, RawJob

PAGES_AT_ONCE = 4


def split_locations(value: str | None) -> list[str]:
    """'New York, NY (HQ); Remote (Canada)' -> ['New York, NY (HQ)', 'Remote (Canada)']"""
    return [p.strip() for p in re.split(r"[;|]", value or "") if p.strip()]


def board_name(uri: str, ats: str) -> str:
    """'https://jobs.lever.co/saviynt' -> 'saviynt' (a bare 'saviynt' works too)."""
    name = urlparse(uri).path.strip("/").split("/")[0]
    if not name:
        raise ValueError(f"no {ats} board name in {uri!r}")
    return name


class KnownRun:
    """The refresh stop rule, for sites that list newest first. Feed it role ids in
    order; True once `KNOWN_JOB_BUFFER` (config.py) in a row are ones we already
    have. On a full pull `known` is empty, so it never fires."""

    def __init__(self, known: Set[str]) -> None:
        self.known = known
        self.limit = config.KNOWN_JOB_BUFFER
        self.run = 0

    def reached(self, ids: Iterable[str]) -> bool:
        done = False
        for role_id in ids:
            self.run = self.run + 1 if role_id in self.known else 0
            done = done or self.run >= self.limit
        return done


class Adapter(ABC):
    """One way of reading one kind of careers site.

    Subclasses implement fetch_jobs and build every RawJob through `self.job`.
    Return everything the site lists; throwing jobs out is clean.py's work.
    `known` is the role ids already saved for this org (empty on a full pull).
    Only newest-first sites can use it to stop early.
    """

    def __init__(self, org: Org) -> None:
        self.org = org

    def job(
        self,
        role_id: object,
        title: str,
        url: str | None,
        locations: Iterable[str | None] = (),
        posted: date | datetime | None = None,
        workplace: str = "",
    ) -> RawJob:
        return RawJob(
            ats=self.org["ats"],
            org_name=self.org["name"],
            role_id=str(role_id),
            title=title.strip(),
            url=url,
            locations=list(
                dict.fromkeys(p for p in locations if p)
            ),  # dedupe, keep order
            posted=posted,
            workplace=workplace,
        )

    async def newest_first[T](
        self,
        fetch: Callable[[int], Awaitable[list[T]]],
        role_id: Callable[[T], object],
        known: Set[str],
    ) -> AsyncGenerator[list[T]]:
        """Yield the jobs of page 0, 1, 2, ... until the list ends (an empty or
        repeated page) or the stop rule fires. A failure after the first page ends
        the walk and keeps what was read."""
        stop = KnownRun(known)
        listed: set[str] = set()
        page = 0
        while True:
            batch = await asyncio.gather(
                *(fetch(p) for p in range(page, page + PAGES_AT_ONCE)),
                return_exceptions=True,
            )
            for rows in batch:
                if isinstance(rows, BaseException):
                    if page == 0:
                        raise rows
                    print(
                        f"{self.org['name']}: page {page} failed ({rows!r}),"
                        " run a full pull later to get the rest"
                    )
                    return
                fresh = [r for r in rows if str(role_id(r)) not in listed]
                if not fresh:
                    return
                ids = [str(role_id(r)) for r in fresh]
                listed.update(ids)
                yield fresh
                if stop.reached(ids):
                    return
                page += 1

    @abstractmethod
    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]: ...
