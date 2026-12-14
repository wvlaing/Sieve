"""Step 1: adapters -> jobs_raw. Then step 2 (clean.py) rebuilds jobs_clean.

refresh: each site is read until we hit jobs we already have.
full:    everything is read again and existing rows are updated.

Everything the sites list is saved. Throwing out jobs older than MAX_AGE_KEPT_DAYS
(config.py) is the first step of cleaning, not of pulling.

Orgs switched off on the Companies tab are hidden from the page. A full pull still
reads them. A refresh skips them only when asked (`only_enabled`, which the page's
refresh button does), so a refresh run on a server keeps them current.

Run it by hand with `python -m backend.pipeline.pull` (add `full` for a full pull).
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from backend import database
from backend.adapters import ADAPTERS
from backend.models import Org
from backend.pipeline import clean

HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

type Progress = Callable[[int, int], None]  # (orgs done, orgs in all)


@dataclass(frozen=True, slots=True)
class PullResult:
    new: int  # jobs we had never seen
    failed: int  # orgs that did not answer


async def _pull(
    orgs: list[Org], full: bool, on_progress: Progress | None
) -> PullResult:
    known = database.known_ids()
    ready = [o for o in orgs if o["ats"] in ADAPTERS]
    done = new = failed = 0
    seconds: dict[str, float] = {}

    async def one(client: httpx.AsyncClient, org: Org) -> None:
        nonlocal done, new, failed
        name = org["name"]
        saved = known.get(name, set())
        start = time.monotonic()
        try:
            adapter = ADAPTERS[org["ats"]](org)
            # A full pull tells the adapter we have nothing, so it never stops early.
            jobs = await adapter.fetch_jobs(client, set() if full else saved)
            jobs = list({j.role_id: j for j in jobs}.values())
            # saved org by org, so stopping halfway keeps what finished
            await asyncio.to_thread(database.save_raw, jobs)
        except Exception as e:  # one broken site must not sink the rest
            seconds[name] = round(time.monotonic() - start, 1)
            print(f"{name}: failed after {seconds[name]}s ({e!r})")
            failed += 1
        else:
            fresh = sum(j.role_id not in saved for j in jobs)
            new += fresh
            seconds[name] = round(time.monotonic() - start, 1)
            print(f"{name}: {len(jobs)} read, {fresh} new, {seconds[name]}s")
        done += 1
        if on_progress:
            on_progress(done, len(ready))

    for org in orgs:
        if org["ats"] not in ADAPTERS:
            print(f"{org['name']}: no adapter for {org['ats']!r} yet, skipped")
    async with httpx.AsyncClient(
        headers=HEADERS, timeout=30, follow_redirects=True
    ) as client:
        await asyncio.gather(*(one(client, o) for o in ready))
    database.save_pull_seconds(seconds)
    return PullResult(new, failed)


def run(
    full: bool = False,
    on_progress: Progress | None = None,
    only_enabled: bool = False,
) -> PullResult:
    """Blocking; the server runs it in a thread."""
    print(f"Starting {'full pull' if full else 'refresh'}")
    orgs = database.load_orgs(only_enabled)
    result = asyncio.run(_pull(orgs, full, on_progress))
    kept = clean.rebuild()
    print(f"Done: {result.new} new, {kept} clean jobs, {result.failed} orgs failed")
    return result


if __name__ == "__main__":
    import sys

    database.setup()
    run(full="full" in sys.argv[1:])
