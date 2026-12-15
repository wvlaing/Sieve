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


# Jobs are kept until they are this many days old (by `posted`): just under a year.
# Cleaning starts by deleting older ones from jobs_raw, and jobs_clean is rebuilt from
# what is left. Known flaw, accepted for simplicity: see TODO.md.
MAX_AGE_KEPT_DAYS = 360

# The page's settings (gear icon) are saved in the database. These are what they start
# as, and the most each may be set to. "Days shown" can't go past MAX_AGE_KEPT_DAYS,
# since older jobs are gone anyway.
DEFAULT_SHOWN_DAYS = 30
DEFAULT_PAGE_SIZE = 500
MAX_PAGE_SIZE = 5000

# A refresh of a newest-first site stops after this many jobs in a row that are
# already saved. Lower is faster but riskier: a new job hiding below a run of saved
# ones is missed until a full pull.
KNOWN_JOB_BUFFER = 15
