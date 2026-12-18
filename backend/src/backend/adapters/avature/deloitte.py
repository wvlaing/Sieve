"""
Deloitte's servers are embarrassingly slow. Genuinely, a Commodore 64 on dial-up would run laps around whatever goodwill parts-bin special this site is deployed on.

Measured performance: job pages take approximately 1.4 seconds each, regardless of concurrency. Running 8 requests concurrently produced essentially the same total runtime as 2, with individual requests taking around 5 seconds and timing out. Keep `DETAILS_AT_ONCE` at 2.
"""

import asyncio
import html
import re
import time
from collections.abc import Set
from typing import NamedTuple
from urllib.parse import parse_qsl, urlsplit

import httpx

from backend.adapters._base import Adapter
from backend.adapters.avature import BROWSER
from backend.models import Org, RawJob
from backend.utils import net, places

URL = "https://apply.deloitte.com/en_US/careers/SearchJobs/"
PAGE_SIZE = 10  # the site's page size, a bigger one is untested
DETAILS_AT_ONCE = 2
OPEN_MULTIPLE = (
    True  # False = no per-job requests: "Multiple Locations" is saved as it is
)
MAX_LISTED = 150  # jobs read in one run; a refresh usually stops sooner, at saved jobs
HEADERS = {**BROWSER, "Accept": "text/html"}

ITEM_SPLIT = '<article class="article--result'
LINK_RE = re.compile(r'href="([^"]*/JobDetail/[^"]*?/(\d+))"[^>]*>(.*?)</a>', re.S)
# "Deloitte US | Deloitte Tax LLP | Multiple Locations", one <span> each
SUBTITLE_RE = re.compile(r'__subtitle">(.*?)</div>', re.S)
SPAN_RE = re.compile(r"<span[^>]*>(.*?)</span>", re.S)
COUNT_RE = re.compile(r"Same\s+job\s+available\s+in\s+(\d+)\s+locations?", re.I)


class Listing(NamedTuple):
    id: str
    url: str
    title: str
    location: str


def clean(s: str) -> str:
    return " ".join(html.unescape(s).split())


def non_us(row: Listing) -> bool:
    """A job the list already places outside the US: not worth opening its page."""
    return bool(row.location) and row.location != "Multiple Locations" and places.is_non_us(row.location)  # fmt: skip


def parse_list(page: str) -> list[Listing]:
    rows = []
    for chunk in page.split(ITEM_SPLIT)[1:]:
        if not (link := LINK_RE.search(chunk)):
            continue
        subtitle = SUBTITLE_RE.search(chunk)
        spans = SPAN_RE.findall(subtitle[1]) if subtitle else []
        rows.append(
            Listing(
                link[2],
                html.unescape(link[1]),
                clean(link[3]),
                clean(spans[-1]) if spans else "",
            )
        )
    return rows


def parse_locations(page: str) -> list[str]:
    """The lines under 'Same job available in N locations' on a job's own page."""
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S | re.I)
    # the heading may have tags around the number, so match it without them
    text = re.sub(r"</?(?:strong|b|em|span|a)\b[^>]*>", " ", text)
    text = re.sub(r"<[^>]+>", "\n", text)
    if not (found := COUNT_RE.search(text)):
        return []
    lines = (clean(line) for line in text[found.end() :].split("\n"))
    return [line for line in lines if "," in line][: int(found[1])]


class Deloitte(Adapter):
    """Deloitte's Avature pages: 10 jobs a page as HTML, newest first. Its posted dates
    are wrong, so there are none: `posted` is None and a job ages from the day we first
    saw it (like KPMG). A job's own page is opened only for the places, when the list
    says "Multiple Locations". The first run reads at most MAX_LISTED jobs; a refresh
    stops at the first saved jobs (KNOWN_JOB_BUFFER in config.py)."""

    def __init__(self, org: Org) -> None:
        super().__init__(org)
        self.gate = asyncio.Semaphore(DETAILS_AT_ONCE)
        self.times: list[float] = []  # seconds each job page took, for the summary line
        # Any ?filters on the saved link (a US-only location, say) go on every request
        self.query = dict(parse_qsl(urlsplit(org["uri"]).query))

    async def _rows(self, client: httpx.AsyncClient, page: int) -> list[Listing]:
        # httpx drops any ?query written into URL when params are given, so the sort
        # goes here. The first page takes `sort`; its "next" links use `jobSort`.
        params = {
            **self.query,
            "sort": "date",
            "jobSort": "date",
            "jobRecordsPerPage": PAGE_SIZE,
            "jobOffset": page * PAGE_SIZE,
        }
        r = await net.get(client, URL, params=params, headers=HEADERS)
        rows = parse_list(r.text)
        if page == 0 and not rows:
            raise ValueError("no jobs found in Deloitte's search page")
        return rows

    async def _job(self, client: httpx.AsyncClient, row: Listing) -> RawJob | None:
        places = [row.location]
        if OPEN_MULTIPLE and row.location == "Multiple Locations":
            start = time.monotonic()
            try:
                async with self.gate:
                    start = (
                        time.monotonic()
                    )  # time the request, not the wait for a slot
                    r = await net.get(client, row.url, headers=HEADERS)
            except httpx.HTTPError as e:
                status = (
                    e.response.status_code
                    if isinstance(e, httpx.HTTPStatusError)
                    else "-"
                )
                print(f"Deloitte: job {row.id} failed after {time.monotonic() - start:.1f}s, status {status}, {e!r}")  # fmt: skip
                return None
            self.times.append(time.monotonic() - start)
            places = parse_locations(r.text)
            if not places:
                print(f"Deloitte: no locations read for {row.url}")
        return self.job(row.id, row.title, row.url, places)

    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        # Saved jobs are left out: the database keeps them as they are.
        # The list is read first, then every job page that is needed is opened at
        # once (DETAILS_AT_ONCE at a time), not one list page's worth after another.
        rows: list[Listing] = []
        listed = 0
        pages = self.newest_first(
            lambda page: self._rows(client, page), lambda r: r.id, known
        )
        async for page in pages:
            listed += len(page)
            rows += [r for r in page if r.id not in known and not non_us(r)]
            if listed >= MAX_LISTED:
                break
        start = time.monotonic()
        opened = await asyncio.gather(*(self._job(client, r) for r in rows))
        if self.times:  # a request over ~2s was almost certainly retried (429/5xx)
            slow = sum(t > 2 for t in self.times)
            print(
                f"Deloitte: {len(self.times)} job pages in {time.monotonic() - start:.0f}s, "
                f"average {sum(self.times) / len(self.times):.1f}s, slowest "
                f"{max(self.times):.1f}s, {slow} over 2s"
            )
        return [job for job in opened if job]
