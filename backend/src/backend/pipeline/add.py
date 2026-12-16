"""Adding a company from the page's "Add new company" form."""

from urllib.parse import urlparse

from backend import database
from backend.adapters._base import board_name
from backend.models import Org
from backend.pipeline.detect import detect

# ATSs whose address must end with the company's name, like .../ramp
TOKEN_BASED = {"ashby", "greenhouse", "lever"}


class AddError(ValueError):
    """The message is shown on the page."""


def add(name: str, url: str) -> str:
    """Save a new company and return the line the page shows. Its jobs arrive with
    the next refresh."""
    name, url = name.strip(), url.strip()
    if not name:
        raise AddError("Name is empty")
    if not (found := detect(url, name)):
        raise AddError(f"Don't know how to read {urlparse(url).hostname or url!r} yet")
    ats, url = found
    if ats in TOKEN_BASED:
        try:
            board_name(url, ats)
        except ValueError as e:
            raise AddError(str(e)) from e
    if name.casefold() in {o["name"].casefold() for o in database.load_orgs()}:
        raise AddError(f"{name} is already there")
    database.add_org(Org(name=name, ats=ats, uri=url, enabled=True))
    return f"Added {name} ({ats}). Its jobs arrive with the next refresh."
