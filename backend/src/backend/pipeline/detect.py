import re
from collections import Counter
from urllib.parse import parse_qs, urlparse

import httpx

# String -> corrisponding ATS
HOSTS = {
    "jobs.ashbyhq.com": "ashby",
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.apple.com": "apple",
}

# Stage 2: adapter name -> pattern to find in the page's HTML.
# The matched text is what gets saved as the company's address.
PHRASES = {
    "ashby": re.compile(r"https?://jobs\.ashbyhq\.com/[\w.-]+"),
    "apple": re.compile(r"https?://jobs\.apple\.com[^\s\"'<>]*"),
    "greenhouse": re.compile(
        r"https?://(?:job-)?boards\.greenhouse\.io/(?!embed\b)[\w.-]+"
    ),
}

GREENHOUSE_API = "https://boards-api.greenhouse.io/v1/boards"
MAX_GUESSES = 15

# Signs that a page runs on Greenhouse even though it never links to it.
_IS_GREENHOUSE = re.compile(r"greenhouse_?id|gh_jid", re.IGNORECASE)

# Where a company's name shows up on its own pages.
_TITLE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_TWITTER = re.compile(r"""twitter:site["']\s+content=["']@?(\w+)""", re.IGNORECASE)
_SITE_NAME = re.compile(r"""og:site_name["']\s+content=["']([^"']+)""", re.IGNORECASE)
_ABOUT = re.compile(
    r"\b(?:About|Here at|Join|Welcome to)\s+"
    r"([A-Z][\w&.'-]*(?:\s+[A-Z][\w&.'-]*){0,2})"
)
_NOT_A_NAME = {
    "us",
    "the",
    "our",
    "you",
    "your",
    "this",
    "that",
    "these",
    "we",
    "a",
    "an",
}
_TLD = re.compile(r"\.(?:com|io|ai|co|net|org|app|dev)\b")
_LEGAL = re.compile(r"\b(?:inc|llc|ltd|corp|corporation|co|company|gmbh|plc)\b\.?")
_CAREERS = re.compile(r"\b(?:careers?|jobs?|hiring|openings?)\b", re.IGNORECASE)


def _variants(text: str) -> list[str]:
    """'Stripe, Inc.' -> ['stripeinc', 'stripe']; 'Palo Alto' -> ['paloalto', 'palo-alto']"""
    text = text.casefold()
    stripped = _LEGAL.sub("", _TLD.sub("", text))
    words = re.findall(r"[a-z0-9]+", stripped)
    return [
        v
        for v in (
            "".join(re.findall(r"[a-z0-9]+", text)),
            "".join(words),
            "-".join(words),
        )
        if v
    ]


def _name_sources(url: str, html: str, name: str) -> list[str]:
    """Every place the company's name might be read from, best guess first."""
    labels = (urlparse(url).hostname or "").split(".")
    sources = [name, labels[-2] if len(labels) > 1 else ""]
    for pattern in (_TWITTER, _SITE_NAME):
        if m := pattern.search(html):
            sources.append(m.group(1))
    if m := _TITLE.search(html):
        for piece in re.split(r"[|\-\u2013\u2014:]", m.group(1)):
            sources.append(_CAREERS.sub("", piece))
    # "About Stripe", "Here at Stripe": the name that comes up most is tried first
    about = Counter(_ABOUT.findall(html))
    for phrase, _ in about.most_common():
        words = phrase.split()
        if words[0].casefold() not in _NOT_A_NAME:
            sources += [phrase, words[0]]
    return sources


def _greenhouse_token(url: str, html: str, name: str) -> str | None:
    """Stage 3: some company sites run on Greenhouse but never link to it (Stripe);
    the page only carries a `greenhouseId` job id. Guess the board token from the
    company's name as it appears around the page, and keep a guess only if
    Greenhouse knows a job id from the url on that board."""
    if not _IS_GREENHOUSE.search(html + url):
        return None
    parts = urlparse(url)
    job_ids = re.findall(r"\d{6,}", f"{parts.path}?{parts.query}")
    guesses = dict.fromkeys(
        v for source in _name_sources(url, html, name) for v in _variants(source)
    )
    for token in list(guesses)[:MAX_GUESSES]:
        for job_id in job_ids:
            try:
                r = httpx.get(f"{GREENHOUSE_API}/{token}/jobs/{job_id}", timeout=15)
            except httpx.HTTPError:
                return None
            if r.status_code == 200:
                return token
    return None


def detect(url: str, name: str = "") -> tuple[str, str] | None:
    """Returns (adapter, address to save), or None if we don't know the site."""
    parts = urlparse(url)
    if ats := HOSTS.get(parts.hostname or ""):
        # .../embed/job_app?for=companyname&token=123: the board is in "for"
        if (
            ats == "greenhouse"
            and parts.path.startswith("/embed/")
            and (board := parse_qs(parts.query).get("for"))
        ):
            url = f"https://boards.greenhouse.io/{board[0]}"
        return ats, url
    try:
        html = httpx.get(url, follow_redirects=True, timeout=15).text
    except httpx.HTTPError:
        return None
    for ats, pattern in PHRASES.items():
        if m := pattern.search(html):
            return ats, m.group(0)
    if token := _greenhouse_token(url, html, name):
        return "greenhouse", f"https://boards.greenhouse.io/{token}"
    return None
