import re
from urllib.parse import urlparse

import httpx

# What to save for each ATS, followed by the board name (Apple and Workday: the whole link).
BOARDS = {
    "greenhouse": "https://boards.greenhouse.io/",
    "ashby": "https://jobs.ashbyhq.com/",
    "lever": "https://jobs.lever.co/",
    "workday": "",
    "apple": "",
}

# Looked for in the url, then in the page. Group 1 is what goes after BOARDS.
PATTERNS = [
    ("greenhouse", r"greenhouse\.io/embed/[^\s\"'<>]*?[?&;]for=([\w-]+)"),
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)"),
    ("greenhouse", r"boards\.greenhouse\.io/(?!embed\b)([\w-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([\w.%-]+)"),
    ("ashby", r"api\.ashbyhq\.com/posting-api/job-board/([\w.%-]+)"),
    ("lever", r"jobs\.lever\.co/([\w.%-]+)"),
    ("lever", r"api\.lever\.co/v0/postings/([\w.%-]+)"),
    ("workday", r"(https?://[\w-]+\.wd\d+\.myworkdayjobs\.com/wday/cxs/[\w-]+/[\w-]+)"),
    (
        "workday",
        r"(https?://[\w-]+\.wd\d+\.myworkdayjobs\.com/(?:[a-z]{2}(?:-[A-Z]{2})?/)?[\w-]+)",
    ),
    ("apple", r"(https?://jobs\.apple\.com[^\s\"'<>]*)"),
]

# Where to ask whether a guessed board exists.
APIS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "lever": "https://api.lever.co/v0/postings/{}",
}

# A Greenhouse (digits) or Ashby / Lever (uuid) job id.
_JOB_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|\d{6,}")
_LEGAL = {"inc", "llc", "ltd", "corp", "corporation", "co", "company", "gmbh", "plc"}


def _find(text: str) -> tuple[str, str] | None:
    for ats, pattern in PATTERNS:
        if m := re.search(pattern, text):
            return ats, BOARDS[ats] + m[1]
    return None


def _tokens(url: str, name: str) -> list[str]:
    """Likely board names: the company's name or domain, alone or with an ending."""
    words = re.findall(r"[a-z0-9]+", name.casefold())
    short = [w for w in words if w not in _LEGAL]
    parts = urlparse(url)
    labels = (parts.hostname or "").split(".")
    domain = labels[-2] if len(labels) > 1 else ""
    guesses = ["".join(short), "-".join(short), "".join(words), domain]
    names = [g for g in dict.fromkeys(guesses) if g]
    # "inc", "io", or a short piece of the path: /us-jobs/ -> preciselyusjobs
    pieces = [re.sub(r"[^a-z0-9]", "", p) for p in parts.path.casefold().split("/")]
    endings = ["inc", "io"] + [p for p in pieces if 0 < len(p) <= 20]
    return list(dict.fromkeys(names + [n + e for n in names for e in endings]))


def _guess(url: str, name: str) -> tuple[str, str] | None:
    """Try every likely name on every ATS. A board holding the job id from the url
    wins; otherwise the first board that has any jobs."""
    ids = set(_JOB_ID.findall(url))
    first = None
    for token in _tokens(url, name):
        for ats, api in APIS.items():
            try:
                r = httpx.get(api.format(token), timeout=15)
                data = r.json() if r.status_code == 200 else []
                # Lever answers with a bare list, the others with {"jobs": [...]}
                jobs = data if isinstance(data, list) else data["jobs"]
            except httpx.HTTPError, ValueError, KeyError:
                continue
            if not jobs:
                continue
            found = ats, BOARDS[ats] + token
            if ids & {str(job.get("id")) for job in jobs}:
                return found
            first = first or found
    return first


def detect(url: str, name: str = "") -> tuple[str, str] | None:
    """Returns (adapter, address to save), or None if we don't know the site."""
    if found := _find(url):
        return found
    try:
        html = httpx.get(url, follow_redirects=True, timeout=15).text
    except httpx.HTTPError:
        html = ""  # can't read the page, but can still guess
    return _find(html) or _guess(url, name)
