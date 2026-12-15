import re
from urllib.parse import urlparse

import httpx

# String -> corrisponding ATS
HOSTS = {
    "jobs.ashbyhq.com": "ashby",
    "jobs.apple.com": "apple",
}

# Stage 2: adapter name -> pattern to find in the page's HTML.
# The matched text is what gets saved as the company's address.
PHRASES = {
    "ashby": re.compile(r"https?://jobs\.ashbyhq\.com/[\w.-]+"),
    "apple": re.compile(r"https?://jobs\.apple\.com[^\s\"'<>]*"),
}


def detect(url: str) -> tuple[str, str] | None:
    """Returns (adapter, address to save), or None if we don't know the site."""
    if ats := HOSTS.get(urlparse(url).hostname or ""):
        return ats, url
    try:
        html = httpx.get(url, follow_redirects=True, timeout=15).text
    except httpx.HTTPError:
        return None
    for ats, pattern in PHRASES.items():
        if m := pattern.search(html):
            return ats, m.group(0)
    return None
