"""Which job-board system a company's page belongs to, going by its address."""

from urllib.parse import urlparse

# host -> adapter name (the module name in adapters/). One line per supported site.
HOSTS = {
    "jobs.ashbyhq.com": "ashby",
    "jobs.apple.com": "apple",
}


def detect(url: str) -> str | None:
    """'https://jobs.ashbyhq.com/ramp' -> 'ashby'. None if we don't know the site."""
    return HOSTS.get(urlparse(url).hostname or "")
