"""The page's settings (the gear icon). They are saved in the database so the backend
uses them too: `days_shown` decides which jobs the page and the Orgs counts include."""

from backend import config, database


class SettingsError(ValueError):
    """A bad setting; the message is shown on the page."""


def load() -> dict[str, int]:
    """Both settings, falling back to the defaults for anything missing or unreadable."""
    saved = database.load_settings()

    def number(key: str, default: int) -> int:
        try:
            return int(saved[key])
        except KeyError, ValueError:
            return default

    return {
        "days_shown": number("days_shown", config.DEFAULT_SHOWN_DAYS),
        "page_size": number("page_size", config.DEFAULT_PAGE_SIZE),
    }


def days_shown() -> int:
    return load()["days_shown"]


def save(days_shown: int, page_size: int) -> dict[str, int]:
    if not 1 <= days_shown <= config.MAX_AGE_KEPT_DAYS:
        raise SettingsError(
            f"Days must be from 1 to {config.MAX_AGE_KEPT_DAYS} "
            "(older jobs are not kept)"
        )
    if not 1 <= page_size <= config.MAX_PAGE_SIZE:
        raise SettingsError(f"Jobs per page must be from 1 to {config.MAX_PAGE_SIZE}")
    database.save_settings({"days_shown": str(days_shown), "page_size": str(page_size)})
    return load()
