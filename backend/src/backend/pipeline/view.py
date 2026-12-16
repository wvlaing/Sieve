"""Step 3: jobs_clean + your filters -> what the page and the Excel file show.

The filters live in the filters table and are edited on the page's Filters tab.
Each has an `applies_to`: '' for every company, or one org's name. A company's own
filters add to the ones for every company.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from backend import database
from backend.models import CleanJob, RawJob
from backend.pipeline import clean, settings
from backend.utils.dates import to_eastern, to_utc, today

ALL = "All Companies"  # what the page calls the filters for every company
KINDS = ("title", "exact", "location")  # also the order the page lists them in


class FilterError(ValueError):
    """A bad edit; the message is shown on the page."""


def _norm(s: str) -> str:
    return " ".join(s.casefold().split())


@dataclass(frozen=True, slots=True)
class Rules:
    """What one company's jobs are judged by."""

    locations: frozenset[str] = frozenset()  # normalized places to drop
    words: tuple[str, ...] = ()  # casefolded; any one in a title drops the job
    titles: frozenset[str] = frozenset()  # normalized whole titles to drop


@dataclass(frozen=True, slots=True)
class Filters:
    default: Rules
    by_org: dict[str, Rules]  # keyed by normalized org name

    def for_org(self, name: str) -> Rules:
        return self.by_org.get(_norm(name), self.default)


def _rules(rows: Iterable[tuple[str, str, str]]) -> Rules:
    rows = list(rows)
    return Rules(
        locations=frozenset(_norm(k) for _, kind, k in rows if kind == "location"),
        words=tuple(
            k.casefold() for _, kind, k in rows if kind == "title" and k.strip()
        ),
        titles=frozenset(_norm(k) for _, kind, k in rows if kind == "exact"),
    )


def load_filters() -> Filters:
    rows = database.load_filters()
    everyone = [r for r in rows if not r[0]]
    names = {r[0] for r in rows if r[0]}
    by_org = {
        _norm(name): _rules([*everyone, *(r for r in rows if r[0] == name)])
        for name in names
    }
    return Filters(_rules(everyone), by_org)


def age_days(job: CleanJob) -> int:
    return (today() - job.posted.date()).days  # clean times are already Eastern


def passes(job: CleanJob, rules: Rules, max_age_days: int) -> bool:
    """Should this job be shown? Also trims its places to the ones worth showing."""
    if age_days(job) > max_age_days:
        return False
    places = [p for p in job.places if _norm(p) not in rules.locations]
    if job.places and not places:
        return False
    job.places = places
    if {_norm(job.title), _norm(job.original_title)} & rules.titles:
        return False
    # the original title, so a filter like "(Hybrid)" still works after tidying
    titles = (
        (job.original_title or job.title).casefold(),
        job.title.casefold(),  # the page's X button saves this tidied form
    )
    return not any(word in t for word in rules.words for t in titles)


def load_view(include_hidden: bool = False) -> list[CleanJob]:
    """The jobs to show, newest first. include_hidden keeps switched-off companies."""
    filters = load_filters()
    hidden = (
        set()
        if include_hidden
        else {o["name"] for o in database.load_orgs() if not o["enabled"]}
    )
    max_age = settings.days_shown()
    kept = [
        j
        for j in database.load_clean()
        if j.org_name not in hidden and passes(j, filters.for_org(j.org_name), max_age)
    ]
    # Newest first. Jobs posted on the same day (the page only shows the day) go by
    # when we first saw them, then by the exact posted time. The ids at the end only
    # make the order the same on every load, so pages don't shuffle.
    kept.sort(
        key=lambda j: (j.posted.date(), j.seen, j.posted, j.org_name, j.role_id),
        reverse=True,
    )
    return kept


@dataclass(slots=True)
class Tally:
    """Where one company's saved jobs went. The four parts add up to `found`."""

    found: int = 0  # every job in jobs_raw
    too_old: int = 0  # posted more than the "days shown" setting ago
    non_us: int = 0  # cleanup: every location (or the title) is outside the US
    filtered: int = 0  # cleanup's junk titles (contract, intern...) plus your filters
    eligible: int = 0  # what the Jobs tab can show


def tally_by_org() -> dict[str, Tally]:
    """Run every saved job through the same steps as the Jobs tab and count where it
    stops. A job is counted once, at the first step that removes it, in this order:
    too old, outside the US, filtered out. So the columns add up."""
    raw = database.load_raw()
    declaring = clean.declaring_orgs(raw)
    filters = load_filters()
    max_age = settings.days_shown()
    tallies: defaultdict[str, Tally] = defaultdict(Tally)
    for job in raw:
        t = tallies[job.org_name]
        t.found += 1
        if _raw_age_days(job) > max_age:
            t.too_old += 1
            continue
        cleaned, kind, _ = clean.explain(job, job.org_name in declaring)
        if cleaned is None:
            if kind == clean.NON_US:
                t.non_us += 1
            else:
                t.filtered += 1
            continue
        cleaned.original_title = job.title  # as load_clean sets it
        if passes(cleaned, filters.for_org(job.org_name), max_age):
            t.eligible += 1
        else:
            t.filtered += 1
    return tallies


def _raw_age_days(job: RawJob) -> int:
    """Same count as `age_days`, for a job that has not been cleaned."""
    assert job.posted is not None  # jobs from jobs_raw always have a posted time
    return (today() - to_eastern(to_utc(job.posted)).date()).days


def filter_rows(org_names: Iterable[str]) -> dict[str, object]:
    """The filters as flat rows for the Filters table: every company first, then
    each org alphabetically. `companies` is every name "Applies to" can take."""
    rows = database.load_filters()
    names = {_norm(n): n for n in [*org_names, *(r[0] for r in rows if r[0])]}
    order = sorted(names.values(), key=str.casefold)
    table = [
        {"applies_to": who or ALL, "type": kind, "keyword": word}
        for who in ["", *order]
        for kind in KINDS
        for word in sorted(
            (r[2] for r in rows if r[0] == who and r[1] == kind),
            key=lambda w: (w.strip().casefold(), w),
        )
    ]
    return {"rows": table, "companies": order}


def edit_filter(
    action: str, applies_to: str, kind: str, keyword: str, org_names: Iterable[str]
) -> None:
    """Add or delete one filter. Raises FilterError if the edit makes no sense."""
    if kind not in KINDS:
        raise FilterError(f"Unknown type {kind!r}")
    if action not in {"add", "delete"}:
        raise FilterError(f"Unknown action {action!r}")
    if not keyword.strip():  # (not stripped: " Speaking" is a real filter)
        raise FilterError("Keyword is empty")

    who = ""
    if _norm(applies_to) not in {_norm(ALL), "global"}:
        known = {_norm(n): n for n in org_names}
        who = known.get(_norm(applies_to), "")
        if not who:
            raise FilterError(f"Unknown company {applies_to!r}")

    if action == "add":
        if not database.add_filter(who, kind, keyword):
            raise FilterError("That filter is already there")
    elif not database.remove_filter(who, kind, keyword):
        raise FilterError("That filter is no longer there")
