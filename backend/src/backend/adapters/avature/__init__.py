"""Every adapter for a site that runs on Avature lives in this folder.

`avature.py` is the generic one: it reads any standard _avature search page, given the
page's link. Next to it are custom adapters for sites that run on Avature but hide it
behind their own page or API (Deloitte, Epic, IBM, KPMG, McKinsey, Slalom), each with its link
built in. adapters/__init__.py reports this folder as the `avature` family, so the
Orgs page can tell these apart from other sites.

A site that is Avature but that neither kind reads is saved with the ats `avature`
and shows up with no jobs: that is the "needs a custom adapter" case.
"""

# Sent with every request by the adapters here that don't have headers of their own
BROWSER = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
