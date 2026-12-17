import asyncio
import json
import re
from collections.abc import Set

import httpx

from backend.adapters._base import Adapter
from backend.models import Org, Raw, RawJob
from backend.utils import net
from backend.utils.dates import parse_posted

PAGE_SIZE = 10  # what the site asks for; a bigger size is untested
PARALLEL = 8  # page requests in flight at once
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
# Tried in order until one finds jobs: the two US spellings, then no filter at all
FILTERS: list[Raw] = [
    {"country": ["United States of America"]},
    {"country": ["United States"]},
    {},
]


def js_object(page: str, marker: str) -> Raw:
    """The {...} that follows `marker` in the page's inline script."""
    start = page.index("{", page.index(marker))
    return json.JSONDecoder().raw_decode(page, start)[0]


class Phenom(Adapter):
    """`uri` is the site's search page: https://careers.adobe.com/us/en/search-results
    That page carries its own settings and a CSRF token. The jobs come from the
    POST the page itself makes for every search and page turn."""

    def __init__(self, org: Org) -> None:
        super().__init__(org)
        self.gate = asyncio.Semaphore(PARALLEL)
        self.job_base = org["uri"].rstrip("/").removesuffix("/search-results") + "/job"
        self.app: Raw = {}  # read from the search page at the start of a pull
        self.headers: dict[str, str] = {}
        self.filter: Raw = {}  # whichever _first_page settles on

    async def _open(self, client: httpx.AsyncClient) -> None:
        """Load the search page for its settings, token and session cookie."""
        uri = self.org["uri"]
        r = await net.get(client, uri, headers={**HEADERS, "Accept": "text/html"})
        self.app = js_object(r.text, "var phApp = phApp ||")
        self.headers = {
            **HEADERS,
            "x-csrf-token": js_object(r.text, "phApp.sessionParams =")["csrfToken"],
            "Origin": self.app["rootDomain"],
            "Referer": uri,
        }

    async def _page(self, client: httpx.AsyncClient, offset: int) -> Raw:
        app = self.app
        body: Raw = {
            "sortBy": "",
            "subsearch": "",
            "from": offset,
            "jobs": True,
            "counts": True,
            "all_fields": [
                "category",
                "raasJobRequisitionType",
                "country",
                "state",
                "city",
                "type",
                "RemoteType",
            ],
            "pageName": app["pageName"],
            "size": PAGE_SIZE,
            "clearAll": False,
            "jdsource": "facets",
            "isSliderEnable": False,
            "pageId": app["pageId"],
            "siteType": app["siteType"],
            "keywords": "",
            "global": True,
            "selected_fields": self.filter,
            "lang": app["locale"],
            "deviceType": app["deviceType"],
            "country": app["country"],
            "refNum": app["refNum"],
            "ddoKey": "refineSearch",
        }
        async with self.gate:
            r = await net.post(
                client, app["widgetApiEndpoint"], json=body, headers=self.headers
            )
        result: Raw = r.json()["refineSearch"]
        if "data" not in result:  # {"tokenAvailable": false} = the token was refused
            raise ValueError(f"Phenom refused the search: {result}")
        return result

    async def _postings(self, client: httpx.AsyncClient, offset: int) -> list[Raw]:
        return (await self._page(client, offset))["data"]["jobs"]

    async def _first_page(self, client: httpx.AsyncClient) -> Raw:
        """Page 0 with the first of FILTERS that finds anything."""
        for self.filter in FILTERS:
            first = await self._page(client, 0)
            if first["totalHits"]:
                break
        return first

    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        await self._open(client)
        first = await self._first_page(client)
        jobs: list[Raw] = first["data"]["jobs"]
        if step := len(jobs):  # step by what came back, in case the site caps the size
            jobs += await net.gather_lists(
                self._postings(client, offset)
                for offset in range(step, first["totalHits"], step)
            )
        # The list isn't newest first, so every page is read; saved jobs are skipped.
        # A full pull passes an empty `known`, so it updates them all.
        parsed = (self._parse(raw) for raw in jobs)
        return [job for job in parsed if job.role_id not in known]

    def _parse(self, raw: Raw) -> RawJob:
        role_id = raw.get("jobId") or raw["reqId"]
        slug = re.sub(r"[^A-Za-z0-9]+", "-", raw["title"]).strip("-")
        return self.job(
            role_id,
            raw["title"],
            f"{self.job_base}/{role_id}/{slug}",
            raw.get("multi_location") or [raw.get("location")],
            # postedDate is midnight UTC, so only the date means anything
            parse_posted((raw.get("postedDate") or "")[:10]),
        )
