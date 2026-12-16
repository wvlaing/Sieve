"""Step 2: jobs_raw -> jobs_clean.

First, jobs older than MAX_AGE_KEPT_DAYS (config.py) are deleted from jobs_raw. Then
jobs_clean is rebuilt from what is left, so it loses them too.

Then it tidies titles and locations and throws out what nobody here wants: outside the US,
contract/temporary, part-time, language-specific, intern/new grad. Personal
preferences belong in the page's filters (later), not here.
"""

import re

from backend import config, database
from backend.models import CleanJob, RawJob
from backend.utils import places
from backend.utils.dates import days_ago

# why a job is thrown out (see `explain`)
NON_US = "non_us"
JUNK = "junk"

# --- what gets thrown out (matched against the original title) ---------------
JUNK_TITLES = {
    "contract": r"\bcontractor\b|\bcontract\b(?!s|[\s-]+(?:manage|special|analyst|admin"
    r"|negotia|attorney|counsel|lifecycle|review|operations|coordinat|compliance))",
    "temporary": r"\btemporary\b|\btemp\b|\bseasonal\b|\bfixed[\s-]term\b",
    "part-time": r"\bpart[\s-]?time\b|\b[1-3]\d\+?[\s-]*(?:hours\b|hrs\b|hour[\s-]+(?:per[\s-]+)?week)",
    "language": r"\bbilingual\b|\bspanish\b|\b(?:portuguese|french|german|italian|dutch|mandarin"
    r"|cantonese|japanese|korean|arabic|hindi|polish|hebrew)[\s-]*speak(?:ing|er)\b",
    "intern / new grad": r"\bintern(?:s|ship)?\b|\bco-op\b|\bapprentice(?:ship)?\b|\bundergrad"
    r"|\b(?:recent|new|university|college)[\s-]+grad(?:uate)?s?\b|\bgraduate program",
}
_JUNK = {why: re.compile(p, re.I) for why, p in JUNK_TITLES.items()}

# A title naming one of these is abroad, unless the locations say it's in the US.
_ABROAD_TITLE = re.compile(
    r"\b(?:india|bangalore|bengaluru|hyderabad|pune|gurgaon|gurugram|noida|chennai|mumbai)\b",
    re.I,
)

# --- title tidying -----------------------------------------------------------
_MODE = r"(?:fully[\s-]+)?(?:remote|hybrid|on-?site|in[\s-]?office|work[\s-]from[\s-]home|wfh)"
_MODE_RE = re.compile(rf"\b{_MODE}\b", re.I)
# words that may sit next to a work mode without meaning anything
_FILLER = re.compile(
    r"\b(?:us|usa|u\.s\.|united states|only|position|role|based|eligible|opportunity"
    r"|work|schedule|or|and|in|\d+\s*days?(?:\s*(?:a|per)\s*week)?)\b",
    re.I,
)
_BRACKETS = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]")
_SEPARATOR = re.compile(r"(\s+[-\u2013\u2014|]\s+|\s*\|\s*|\s*,\s+)")


def _is_mode_note(text: str) -> bool:
    """True for 'Hybrid', 'Remote - US', 'Hybrid, Austin TX'; False for
    'Hybrid Cloud' or 'Remote Sensing'."""
    if not _MODE_RE.search(text):
        return False
    rest = _FILLER.sub(" ", _MODE_RE.sub(" ", text))
    return all(
        not part or places.is_known_place(part)
        for part in (p.strip(" .:+") for p in re.split(r"[,/;&|\-\u2013\u2014]", rest))
    )


def clean_title(title: str) -> str:
    """'Analyst (Hybrid)' / 'Remote - Analyst' / 'Analyst | Onsite' -> 'Analyst'"""
    text = _BRACKETS.sub(lambda m: "" if _is_mode_note(m[1]) else m[0], title)
    parts = _SEPARATOR.split(text)  # [text, separator, text, ...]
    # drop mode notes from the two ends only, never out of the middle of a name
    while len(parts) > 1 and _is_mode_note(parts[-1]):
        del parts[-2:]
    while len(parts) > 1 and _is_mode_note(parts[0]):
        del parts[:2]
    text = "".join(parts)
    text = re.sub(
        rf"^{_MODE}\s*:\s*|\s+-?\s*\b(?:fully remote|remote|hybrid|on-?site)$",
        "",
        text,
        flags=re.I,
    )
    return " ".join(text.split()).strip(" -|,:") or title


def clean_job(job: RawJob, org_declares: bool = False) -> CleanJob | None:
    """The cleaned job, or None to throw it out. `org_declares`: some job from this
    company has a workplace from the ATS, see `declaring_orgs`."""
    return explain(job, org_declares)[0]


def explain(
    job: RawJob, org_declares: bool = False
) -> tuple[CleanJob | None, str, str]:
    """clean_job, plus why a thrown-out job went: (job, kind, reason). `kind` is
    NON_US or JUNK for a thrown-out job and "" for one that stays."""
    for why, rx in _JUNK.items():
        if rx.search(job.title):
            return None, JUNK, f"title looks {why}"

    found = places.normalize_locations(job.locations, f"{job.title} {job.workplace}")
    in_us = [p for p in found.places if not places.is_non_us(p)]
    if found.places and not in_us:
        return None, NON_US, f"every location is outside the US: {found.places}"
    confirmed_us = any(
        p.endswith(places.US) or places.is_country_wide_us(p) for p in in_us
    )
    if _ABROAD_TITLE.search(job.title) and not confirmed_us:
        return None, NON_US, "title names an Indian city and no location says US"

    return _build(job, in_us, found.workplace, org_declares), "", ""


def declaring_orgs(jobs: list[RawJob]) -> set[str]:
    """Companies with at least one job whose ATS data states Remote / Hybrid / Onsite.
    Only job.workplace counts here; a mode parsed out of a title or location doesn't."""
    return {job.org_name for job in jobs if places.workplace(job.workplace)}


def _build(
    job: RawJob, in_us: list[str], found_mode: str, org_declares: bool = False
) -> CleanJob:
    # ATS data first, then what the title/locations say. A job with neither is "Omitted"
    # if its company states it on other jobs (so we know it matters), else left blank.
    mode = places.workplace(job.workplace) or found_mode
    mode = places.workplace(job.workplace) or found_mode
    # "US" / "United States" and nothing more specific counts as remote
    if not mode and in_us and all(places.is_country_wide_us(p) for p in in_us):
        mode = "Remote"
    if not mode and org_declares:
        mode = places.OMITTED
    return CleanJob(
        ats=job.ats,
        org_name=job.org_name,
        role_id=job.role_id,
        title=clean_title(job.title),
        posted=job.posted,  # jobs from jobs_raw always have both times; CleanJob
        seen=job.seen,  # turns them into Eastern
        url=job.url,
        places=in_us,
        workplace=mode,
    )


def rebuild() -> int:
    """Step 1: drop jobs older than MAX_AGE_KEPT_DAYS from jobs_raw. Step 2: redo
    jobs_clean from what is left, so rule changes reach old jobs too and the dropped
    ones are gone from clean as well. Returns how many clean jobs there are.

    Known flaw (see TODO.md): nothing remembers a dropped job, so one that its board
    refreshes and re-dates comes back as new on the next pull. Accepted."""
    dropped = database.prune_older_than(days_ago(config.MAX_AGE_KEPT_DAYS))
    if dropped:
        print(f"Dropped {dropped} jobs older than {config.MAX_AGE_KEPT_DAYS} days")
    raw = database.load_raw()
    declaring = declaring_orgs(raw)
    jobs = [c for job in raw if (c := clean_job(job, job.org_name in declaring))]
    database.replace_clean(jobs)
    return len(jobs)
