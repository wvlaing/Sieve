"""Try every way of reaching an Oracle job board and record what comes back.

    uv run python probe_oracle.py
    uv run python probe_oracle.py <job list url>

Results are printed and saved to probe_results.txt.
"""

import itertools
import re
import sys
import time
from urllib.parse import urlparse

import httpx

URL = "https://jobs.akamai.com/en/sites/CX_1/jobs"
KNOWN_HOST = "https://fa-extu-saasfaprod1.fa.ocs.oraclecloud.com"
API = "/hcmRestApi/resources/latest/recruitingCEJobRequisitions"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)
HEADERS = {
    "none": {},
    "simple": {"User-Agent": "Mozilla/5.0"},
    "browser": {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
    "navigate": {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Upgrade-Insecure-Requests": "1",
    },
}
EXPAND = "requisitionList.secondaryLocations"
FACETS_EXPAND = (
    "requisitionList.workLocation,requisitionList.otherWorkLocations,"
    "requisitionList.secondaryLocations,flexFieldsFacet.values,"
    "requisitionList.requisitionFlexFields"
)
RECENT = (
    "lastSelectedFacet=POSTING_DATES,selectedPostingDatesFacet=7,"
    "sortBy=POSTING_DATES_DESC"
)

log = open("probe_results.txt", "w", encoding="utf-8")
hosts: list[str] = []  # Oracle hosts seen along the way


def say(line: str) -> None:
    print(line)
    log.write(line + "\n")
    log.flush()


def note_hosts(text: str) -> list[str]:
    found = sorted(set(re.findall(r"https://[\w.-]+\.oraclecloud\.com", text)))
    hosts.extend(h for h in found if h not in hosts)
    return found


def get(url: str, headers: dict[str, str], http2: bool) -> httpx.Response | None:
    """One request, redirects not followed so they show up."""
    time.sleep(0.5)
    try:
        with httpx.Client(http2=http2, timeout=30) as client:
            r = client.get(url, headers=headers)
    except (httpx.HTTPError, ImportError) as e:
        say(f"    ERROR {e!r}")
        return None
    say(f"    {r.status_code} {r.http_version} {len(r.text)} chars")
    if location := r.headers.get("location"):
        say(f"    redirects to {location}")
    if found := note_hosts(r.text + " " + r.headers.get("location", "")):
        say(f"    oracle hosts: {found}")
    return r


def probe_pages(url: str) -> None:
    say(f"\n===== PAGE {url}")
    for (name, headers), http2 in itertools.product(HEADERS.items(), [False, True]):
        say(f"  headers={name} http2={http2}")
        r = get(url, headers, http2)
        if r is None:
            continue
        if attrs := re.findall(r'data-(?:apibaseurl|sitenumber)="[^"]*"', r.text):
            say(f"    {attrs}")
        if r.status_code != 200:
            say(f"    body: {' '.join(r.text.split())[:150]}")


def jobs(host: str, site: str, finder: str, headers, http2, expand=EXPAND) -> dict:
    url = f"{host}{API}?onlyData=true&expand={expand}&finder=findReqs;siteNumber={site},{finder}"
    say(f"    finder={finder}")
    r = get(url, headers, http2)
    if r is None:
        return {}
    try:
        item = r.json()["items"][0]
    except (ValueError, KeyError, IndexError):
        say(f"    body: {' '.join(r.text.split())[:150]}")
        return {}
    rows = item.get("requisitionList") or []
    first = f"{rows[0].get('Title')} | {rows[0].get('PostedDate')}" if rows else "-"
    say(f"    total={item.get('TotalJobsCount')} returned={len(rows)} first={first}")
    return item


def probe_api(host: str, site: str) -> None:
    say(f"\n===== API {host} site={site}")
    for name, http2 in itertools.product(["none", "simple", "browser"], [False, True]):
        say(f"  headers={name} http2={http2}")
        headers = HEADERS[name]
        jobs(host, site, "limit=1", headers, http2)
        jobs(host, site, f"limit=3,offset=0,{RECENT}", headers, http2)
        found = jobs(host, site, "facetsList=LOCATIONS,limit=1", headers, http2, FACETS_EXPAND)
        us = next(
            (p["Id"] for p in found.get("locationsFacet") or [] if p["Name"] == "United States"),
            None,
        )
        say(f"    United States facet id: {us}")
        if us:
            jobs(host, site, f"limit=3,offset=0,{RECENT},selectedLocationsFacet={us}", headers, http2)


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else URL
    parts = urlparse(url)
    own = f"{parts.scheme}://{parts.netloc}"
    match = re.search(r"/sites/([\w-]+)", parts.path)
    if not match:
        sys.exit("The url needs /sites/<name> in it")
    site = match[1]

    probe_pages(url)
    if parts.netloc == urlparse(URL).netloc:
        probe_pages(f"{KNOWN_HOST}/hcmUI/CandidateExperience/en/sites/{site}/jobs")
        note_hosts(KNOWN_HOST)

    # the custom domain first: where it redirects to is a clue by itself
    say(f"\n===== API redirect check on {own}")
    get(f"{own}{API}?finder=findReqs;siteNumber={site},limit=1", HEADERS["browser"], False)

    for host in dict.fromkeys([own, *hosts]):
        probe_api(host, site)
    say("\nSaved to probe_results.txt")


if __name__ == "__main__":
    main()
