import asyncio
import re
from collections.abc import Set
from datetime import date, timedelta
from urllib.parse import urlparse

import httpx

from backend.adapters._base import Adapter, split_locations
from backend.models import Org, Raw, RawJob
from backend.utils import net
from backend.utils.dates import today

LIMIT = 20  # Typical workday page limit
# Country id for the United States of America (not every board has it)
US = "bc33aa3152ec42d4995f4791a106ed09"
# The country filter, tried in this order. A board that doesn't know a filter name
# answers 400, and the next one is tried; after the last, no country filter at all.
US_FACETS: list[Raw] = [{"Country": [US]}, {"locationCountry": [US]}]
_LOCALE = re.compile(r"^[a-z]{2}(?:-[A-Z]{2})?$")  # the 'en-US' in /en-US/Site
# What the list says when a job has several places and names none: '2 Locations'
_SEVERAL = re.compile(r"(?:\d+|multiple)\s+locations?", re.I)


def endpoints(uri: str) -> tuple[str, str]:
    """-> (jobs api address, public site address). Takes the page people visit,
    with or without the locale, or the api address itself:

    'https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite'
    -> ('https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs',
        'https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite')"""
    parts = urlparse(uri)
    host = f"{parts.scheme}://{parts.netloc}"
    segments = [s for s in parts.path.split("/") if s]
    if segments[:2] == ["wday", "cxs"] and len(segments) >= 4:
        tenant, site = segments[2], segments[3]
    else:
        tenant = (parts.hostname or "").split(".")[0]
        site = next((s for s in segments if not _LOCALE.match(s)), "")
    if not (parts.scheme and parts.netloc and tenant and site):
        raise ValueError(f"no Workday site in {uri!r}")
    return f"{host}/wday/cxs/{tenant}/{site}/jobs", f"{host}/{site}"


def posted_date(text: str | None) -> date | None:
    """'Posted 5 Days Ago' -> the date 5 days back. 'Posted 30+ Days Ago' counts as 30."""
    if not text:
        return None
    text = text.lower()
    if "today" in text:
        return today()
    if "yesterday" in text:
        return today() - timedelta(days=1)
    if m := re.search(r"\d+", text):
        return today() - timedelta(days=int(m.group()))
    return None


class Workday(Adapter):
    def __init__(self, org: Org) -> None:
        super().__init__(org)
        self.gate = asyncio.Semaphore(4)  # at most 4 pages in flight per company
        self.portal, self.job_base = endpoints(org["uri"])
        self.api_base = self.portal.removesuffix("/jobs")  # + externalPath = one job
        self.host = self.job_base.rsplit("/", 1)[0]
        self.failed = 0  # job pages that didn't answer, this pull
        self.facets: Raw = US_FACETS[0]  # whichever _first_page settles on

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
            "Origin": self.host,
            "Referer": self.job_base,
            "Accept-Language": "en-US",
        }

    async def _page(self, client: httpx.AsyncClient, offset: int) -> Raw:
        async with self.gate:
            r = await net.post(
                client,
                self.portal,
                headers=self._headers(),
                json={
                    "appliedFacets": self.facets,
                    "limit": LIMIT,
                    "offset": offset,
                    "searchText": "",
                },
            )
        return r.json()

    async def _detail(self, client: httpx.AsyncClient, path: str) -> Raw:
        """One job's own page, for the places the list leaves out."""
        async with self.gate:
            r = await net.get(client, f"{self.api_base}{path}", headers=self._headers())
        return r.json()["jobPostingInfo"]

    async def _postings(self, client: httpx.AsyncClient, offset: int) -> list[Raw]:
        return (await self._page(client, offset))["jobPostings"]

    async def _first_page(self, client: httpx.AsyncClient) -> Raw:
        """Page 0 with the first country filter the board accepts, else with none."""
        for facets in US_FACETS:
            self.facets = facets
            try:
                return await self._page(client, 0)
            except httpx.HTTPStatusError as e:
                if e.response.status_code != 400:
                    raise
        self.facets = {}  # US only failed: try again with no country filter
        return await self._page(client, 0)

    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        """Every posting: page 0 says how many there are, the rest are read together."""
        first = await self._first_page(client)
        rest = await net.gather_lists(
            self._postings(client, offset)
            for offset in range(LIMIT, first["total"], LIMIT)
        )
        postings = [
            raw for raw in first["jobPostings"] + rest if raw.get("externalPath")
        ]
        self.failed = 0
        jobs = await asyncio.gather(
            *(self._job(client, raw, known) for raw in postings)
        )
        if self.failed:
            print(
                f"{self.org['name']}: {self.failed} jobs left out because their page "
                "failed, the next refresh tries them again"
            )
        return [job for job in jobs if job]

    async def _job(
        self, client: httpx.AsyncClient, raw: Raw, known: Set[str]
    ) -> RawJob | None:
        """The job. When the list only says '2 Locations', the places come from the
        job's own page. That costs a request per job, so it is done only for jobs we
        don't have yet: one we already hold is left out (a refresh keeps its saved
        places) and a full pull reads them all again. None if the page failed; the
        job isn't saved, so it counts as new again on the next refresh."""
        job = self._parse(raw)
        if not _SEVERAL.fullmatch((raw.get("locationsText") or "").strip()):
            return job
        if job.role_id in known:
            return None
        try:
            info = await self._detail(client, raw["externalPath"])
        except httpx.HTTPError, KeyError, ValueError:
            self.failed += 1
            return None
        places = [
            p
            for loc in [info.get("location"), *(info.get("additionalLocations") or [])]
            for p in split_locations(loc)
        ]
        return self.job(
            job.role_id, job.title, job.url, places or job.locations, job.posted
        )

    def _parse(self, raw: Raw) -> RawJob:
        path = raw["externalPath"]
        fields = raw.get("bulletFields") or []  # [job id, location, ...]
        # Without locationsText, every field after the id is a location, kept whole
        # ('Boston, 888 Boylston, Corp' is one place with commas in it).
        places = split_locations(raw.get("locationsText")) or [
            f.strip() for f in fields[1:] if f and f.strip()
        ]
        return self.job(
            fields[0] if fields else path,
            raw["title"],
            f"{self.job_base}{path}",
            places,
            posted_date(raw.get("postedOn")),
        )
