import re
from collections.abc import Set

import httpx

from backend.adapters._base import Adapter, board_name, split_locations
from backend.models import Raw, RawJob
from backend.utils import net
from backend.utils.dates import parse_posted

BASE_URL = "https://boards-api.greenhouse.io/v1/boards"

# Some boards (Cloudflare) put only "Hybrid" or "In-Office" in `location` and keep
# the real places in this metadata field.
LOCATION_FIELD = "Job Posting Location"

# A location made only of work-style words, with no place in it.
_VAGUE_RE = re.compile(
    r"^(?:[\s\-,/()]*(?:remote|hybrid|on-?\s?site|in[- ]?office|distributed|flexible))+"
    r"[\s\-,/()]*$",
    re.IGNORECASE,
)


def _metadata_places(raw: Raw) -> list[str]:
    """The places listed in the job's metadata field, or [] if it has none."""
    for item in raw.get("metadata") or []:
        if str(item.get("name") or "").casefold() == LOCATION_FIELD.casefold():
            value = item.get("value")
            values = value if isinstance(value, list) else [value]
            return [p for v in values if isinstance(v, str) for p in split_locations(v)]
    return []


def job_locations(raw: Raw) -> list[str]:
    """`location.name`, unless it names no place (Hybrid, In-Office, Remote...) and
    the metadata field does, in which case the metadata places win."""
    names = split_locations((raw.get("location") or {}).get("name"))
    if names and not all(_VAGUE_RE.match(n) for n in names):
        return names
    return _metadata_places(raw) or names


class Greenhouse(Adapter):
    async def fetch_jobs(
        self, client: httpx.AsyncClient, known: Set[str]
    ) -> list[RawJob]:
        """The whole job list in one request (no content=true, so no descriptions)."""
        token = board_name(self.org["uri"], "greenhouse")
        r = await net.get(client, f"{BASE_URL}/{token}/jobs")
        return [
            self.job(
                raw["id"],
                raw["title"],
                raw.get("absolute_url"),
                job_locations(raw),
                parse_posted(raw.get("first_published")),
            )
            for raw in r.json()["jobs"]
        ]
