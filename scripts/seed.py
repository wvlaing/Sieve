# /// script
# requires-python = ">=3.10"
# dependencies = ["psycopg[binary]>=3.2"]
# ///
"""One-off loader: puts scripts/seed.sql into your Postgres. Standalone, it imports
nothing from backend/. The tables must exist already (run `uv run sieve orgs` once
from backend/ to create them).

    uv run scripts/seed.py                  # loads scripts/seed.sql
    uv run scripts/seed.py my_own_list.sql  # loads another file
Connection details come from the .env in the repo root (see .env_example).
"""

import sys
from pathlib import Path

import psycopg

here = Path(__file__).resolve().parent
env = {}
for line in (here.parent / ".env").read_text().splitlines():
    key, sep, value = line.partition("=")
    if sep and not line.lstrip().startswith("#"):
        env[key.strip()] = value.strip().strip("'\"")

sql = Path(sys.argv[1] if len(sys.argv) > 1 else here / "seed.sql").read_text(
    encoding="utf-8"
)
with psycopg.connect(
    dbname=env["DB_NAME"],
    host=env.get("HOST"),
    port=env.get("PORT"),
    user=env.get("PG_USER"),
    password=env.get("PG_PASSWORD"),
) as con:
    cur = con.execute(sql)
    while True:
        print(f"{cur.rowcount} rows added")
        if not cur.nextset():
            break
