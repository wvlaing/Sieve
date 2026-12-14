from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, TypedDict

from backend.utils.dates import to_eastern

type Raw = dict[str, Any]


class Org(TypedDict):
    """One company"""

    name: str
    ats: str
    uri: str
    enabled: bool  # False = hidden from the page and skipped by the refresh button


@dataclass(slots=True)
class RawJob:
    """A single job posting, no cleaning or normalizing is done at this stage"""

    ats: str
    org_name: str
    role_id: str
    title: str
    url: str | None = None  # url of job posting
    locations: list[str] = field(default_factory=list)  # `field` gives each job its own list; a plain [] would be shared by all jobs  # fmt: skip
    posted: date | datetime | None = None  # as the board gave it; db.save_raw fills in what's missing from `seen`  # fmt: skip
    seen: datetime | None = None  # when this job was first seen, set when saved
    workplace: str = ""  # whatever the adapter can tell, "" = unknown


@dataclass(slots=True)
class CleanJob:
    """A RawJob that survived cleanup. Times are on the Eastern clock."""

    ats: str
    org_name: str
    role_id: str
    title: str  # workplace clutter removed
    posted: datetime
    seen: datetime
    url: str | None = None
    places: list[str] = field(default_factory=list)  # `locations`, cleaned
    workplace: str = ""  # "Onsite" / "Remote" / "Hybrid" / "" (unknown)
    original_title: str = ""  # from jobs_raw, so title filters can still see it all

    def __post_init__(self) -> None:
        # runs however the job was made, so clean times are always Eastern
        self.posted = to_eastern(self.posted)
        self.seen = to_eastern(self.seen)
