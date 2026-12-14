import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]  # Repo root is 3 folders up from here
FRONTEND_DIR = ROOT_DIR / "frontend"
FRONTEND_DIST = FRONTEND_DIR / "dist"  # what `npm run build` makes


def _read_env(path: Path) -> dict[str, str]:
    """Parse KEY=value lines from a .env file."""
    if not path.is_file():  # missing .env: return an empty dict
        return {}
    values = {}  # creates empty dict the following loop fills
    for line in path.read_text(encoding="utf-8").splitlines():  # for each line in file
        line = line.strip()  # throw out trailing spaces
        if not line or line.startswith("#"):  # skip blank lines and comments
            continue
        key, separator, value = line.partition("=")  # split is at first =
        if separator:  # only keep lines that had an =
            values[key.strip()] = value.strip().strip("'\"")  # trim off spaces and quotes # fmt: skip
    return values


# Merge runtime env with .env, .env is later so it takes priority
_ENV = {**os.environ, **_read_env(ROOT_DIR / ".env")}

DB_NAME = _ENV.get("DB_NAME")
DB_CONNECT = {
    key: value
    for key, value in {
        "host": _ENV.get("HOST"),
        "port": _ENV.get("PORT"),
        "user": _ENV.get("PG_USER"),
        "password": _ENV.get("PG_PASSWORD"),
    }.items()
    if value
}

# Where the website listens. 0.0.0.0 = reachable from other machines on the network
# (a server); use 127.0.0.1 to keep it to this computer. WEB_PORT is not the Postgres
# PORT above.
WEB_HOST = _ENV.get("WEB_HOST", "0.0.0.0")
WEB_PORT = int(_ENV.get("WEB_PORT", "8000"))


# Jobs are kept until they are this many days old (by `posted`). Cleaning starts by
# deleting older ones from jobs_raw, and jobs_clean is rebuilt from what is left.
# Known flaw, accepted for simplicity: see TODO.md. How old a job the page shows is a
# separate, later choice.
MAX_AGE_KEPT_DAYS = 90

# Jobs older than this (by `posted`) are hidden from the page and the Excel export.
# They stay in the database until they pass MAX_AGE_KEPT_DAYS.
MAX_AGE_SHOWN_DAYS = 30

# A refresh of a newest-first site stops after this many jobs in a row that are
# already saved. Lower is faster but riskier: a new job hiding below a run of saved
# ones is missed until a full pull.
KNOWN_JOB_BUFFER = 15
