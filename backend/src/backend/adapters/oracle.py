import re
from collections.abc import Set
from urllib.parse import urlparse

import httpx

from backend.adapters._base import Adapter
from backend.models import Org, Raw, RawJob
from backend.utils import net
from backend.utils.dates import parse_posted

API_PATH = "/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
EXPAND = "requisitionList.secondaryLocations"
# what the website asks for when it wants the filter lists
FACETS_EXPAND = (
    "requisitionList.workLocation,requisitionList.otherWorkLocations,"
    "requisitionList.secondaryLocations,flexFieldsFacet.values,"
    "requisitionList.requisitionFlexFields"
)
PAGE_SIZE = 25  # what the site asks for; paging assumes the server honors it
# Oracle boards are bloated, so only the last 7 days are ever read, newest first
RECENT = (
    "lastSelectedFacet=POSTING_DATES,selectedPostingDatesFacet=7,"
    "sortBy=POSTING_DATES_DESC"
)
# company domains (Akamai's, say) answer 403 to a request that doesn't look like a browser
_BROWSER = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
PAGE_HEADERS = {
    **_BROWSER,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1",
}
API_HEADERS = {**_BROWSER, "Accept": "application/json"}
# what a page on a company's own domain says about where its API really is
_API_HOST = re.compile(r'data-apibaseurl="(https://[\w.-]+\.oraclecloud\.com)[:/"]')
_SITE_NUMBER = re.compile(r'data-sitenumber="([\w-]+)"')


def api_of(uri: str, html: str) -> tuple[str, str]:
    """-> (api host, site number). Taken from the page, else from the address."""
    parts = urlparse(uri)
    host = _API_HOST.search(html)
    site = _SITE_NUMBER.search(html) or re.search(r"/sites/([\w-]+)", parts.path)
    if not site:
        raise ValueError(f"no Oracle site in {uri!r}")
    return host[1] if host else f"{parts.scheme}://{parts.netloc}", site[1]


def search_url(api: str, site: str, finder: str, expand: str = EXPAND) -> str:
    """Built by hand (not via params=) so the finder string goes out exactly the
    way the website sends it."""
    return (
        f"{api}{API_PATH}?onlyData=true&expand={expand}"
        f"&finder=findReqs;siteNumber={site},{finder}"
    )


class Oracle(Adapter):
    """`uri` is the board's job list, on Oracle's domain or the company's own:
    https://x.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs
    https://careers.oracle.com/en/sites/jobsearch/jobs
    Reads the last 7 days, United States only where the board has that filter."""

    def __init__(self, org: Org) -> None:
        super().__init__(org)
        self.job_base = org["uri"].rstrip("/").removesuffix("/jobs") + "/job"
        self.api = self.site = self.us = ""  # found out at the start of a pull

    async def _search(
        self, client: httpx.AsyncClient, finder: str, expand: str = EXPAND
    ) -> Raw:
        """The payload is a single item holding the jobs and the filter lists."""
        url = search_url(self.api, self.site, finder, expand)
        items = (await net.get(client, url, headers=API_HEADERS)).json().get(
            "items"
        ) or []
        return items[0] if items else {}

    async def _us_filter(self, client: httpx.AsyncClient) -> str:
        """The board's own id for 'United States' differs from board to board."""
        found = await self._search(
            client, "facetsList=LOCATIONS,limit=1", FACETS_EXPAND
        )
        for place in found.get("locationsFacet") or []:
            if place["Name"] == "United States":
                return f",selectedLocationsFacet={place['Id']}"
        return ""

    async def _postings(self, client: httpx.AsyncClient, offset: int) -> list[Raw]:
        finder = f"limit={PAGE_SIZE},offset={offset},{RECENT}{self.us}"
        return (await self._search(client, finder)).get("requisitionList") or []

    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        uri = self.org["uri"]
        page = await net.get(client, uri, headers=PAGE_HEADERS)
        self.api, self.site = api_of(uri, page.text)
        self.us = await self._us_filter(client)
        pages = self.newest_first(
            lambda page: self._postings(client, page * PAGE_SIZE),
            lambda raw: raw["Id"],
            known,
        )
        return [self._parse(raw) async for rows in pages for raw in rows]

    def _parse(self, raw: Raw) -> RawJob:
        return self.job(
            raw["Id"],
            raw["Title"],
            f"{self.job_base}/{raw['Id']}",
            [
                raw.get("PrimaryLocation"),
                *(s.get("Name") for s in raw.get("secondaryLocations") or []),
            ],
            parse_posted(raw.get("PostedDate")),
            workplace=raw.get("WorkplaceType") or "",
        )
