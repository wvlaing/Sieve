import asyncio
import html
import re
from collections.abc import Set
from typing import NamedTuple
from urllib.parse import parse_qsl, urljoin, urlsplit

import httpx

from backend.adapters._base import Adapter
from backend.adapters.avature import BROWSER
from backend.models import Org, RawJob
from backend.pipeline import settings
from backend.utils import net, places
from backend.utils.dates import days_ago, parse_posted, to_utc

PAGE_SIZE = 10  # the site's page size, a bigger one is untested
DETAILS_AT_ONCE = 4
HEADERS = {**BROWSER, "Accept": "text/html"}

ITEM_SPLIT = '<article class="article--result'
LINK_RE = re.compile(r'href="([^"]*/JobDetail/[^"]*?/(\d+))"[^>]*>(.*?)</a>', re.S)
# "Deloitte US | Deloitte Tax LLP | Multiple Locations", one <span> each
SUBTITLE_RE = re.compile(r'__subtitle">(.*?)</div>', re.S)
SPAN_RE = re.compile(r"<span[^>]*>(.*?)</span>", re.S)
MULTIPLE_RE = re.compile(r"multiple\s+locations?", re.I)
COUNT_RE = re.compile(r"Same\s+job\s+available\s+in\s+(\d+)\s+locations?", re.I)
# from the JobPosting data in a job's page
DATE_RE = re.compile(r'"datePosted"\s*:\s*"(\d{4}-\d{2}-\d{2})')


class Listing(NamedTuple):
    id: str
    url: str
    title: str
    location: str


def clean(s: str) -> str:
    return " ".join(html.unescape(s).split())


def non_us(row: Listing) -> bool:
    """A job the list already places outside the US: not worth opening its page."""
    return bool(row.location) and not MULTIPLE_RE.fullmatch(row.location) and places.is_non_us(row.location)  # fmt: skip


def parse_list(page: str, base: str) -> list[Listing]:
    rows = []
    for chunk in page.split(ITEM_SPLIT)[1:]:
        if not (link := LINK_RE.search(chunk)):
            continue
        subtitle = SUBTITLE_RE.search(chunk)
        spans = SPAN_RE.findall(subtitle[1]) if subtitle else []
        rows.append(
            Listing(
                link[2],
                urljoin(base, html.unescape(link[1])),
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


class Avature(Adapter):
    """Any standard Avature search page. `uri` is the page's link, like
    https://apply.deloitte.com/en_US/careers/SearchJobs/ (keep its ?filters, e.g. a US-only location).
    10 jobs a page as HTML, newest first. Each new job's own page is opened for its
    posted date, and for the places when the list says nothing or "Multiple
    Locations". Stops at jobs too old to be shown.

    Avature sites that hide this page behind their own site or API have their own
    adapter in this folder. A site this one can't read raises an error that says so."""

    def __init__(self, org: Org) -> None:
        super().__init__(org)
        self.gate = asyncio.Semaphore(DETAILS_AT_ONCE)
        parts = urlsplit(org["uri"])
        self.url = f"{parts.scheme}://{parts.netloc}{parts.path}"
        # Whatever the saved link carries (a US location filter, say) goes on every request
        self.query = dict(parse_qsl(parts.query))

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
        r = await net.get(client, self.url, params=params, headers=HEADERS)
        rows = parse_list(r.text, self.url)
        if page == 0 and not rows:
            raise ValueError(
                f"{self.org['name']} looks like Avature, but no jobs were found in the "
                "list layout the generic adapter reads: needs a custom adapter"
            )
        return rows

    async def _job(self, client: httpx.AsyncClient, row: Listing) -> RawJob | None:
        name = self.org["name"]
        try:
            async with self.gate:
                r = await net.get(client, row.url, headers=HEADERS)
        except httpx.HTTPError as e:
            print(f"{name}: job {row.id} failed ({str(e).splitlines()[0]})")
            return None
        places = [row.location]
        if not row.location or MULTIPLE_RE.fullmatch(row.location):
            places = parse_locations(r.text)
            if not places:
                print(f"{name}: no locations read for {row.url}")
        found = DATE_RE.search(r.text)
        posted = parse_posted(found[1]) if found else None
        return self.job(row.id, row.title, row.url, places, posted)

    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        # Saved jobs are left out: the database keeps them as they are.
        cutoff = days_ago(settings.days_shown() // 2)
        jobs: list[RawJob] = []
        pages = self.newest_first(
            lambda page: self._rows(client, page), lambda r: r.id, known
        )
        async for rows in pages:
            new = [r for r in rows if r.id not in known and not non_us(r)]
            opened = await asyncio.gather(*(self._job(client, r) for r in new))
            found = [j for j in opened if j]
            jobs += found
            if new and not found:
                print(f"{self.org['name']}: every job page on this list page failed")
                break
            if found and all(j.posted and to_utc(j.posted) < cutoff for j in found):
                break
        return jobs
