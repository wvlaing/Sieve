"""`uv run sieve`: check everything is in place, then run the website.

uv run sieve                       start the server (Ctrl+C stops it)
uv run sieve refresh               pull new jobs once and exit
uv run sieve full                  pull everything again once and exit
uv run sieve orgs                  list the companies
uv run sieve sql "STATEMENT"       run SQL (or -f FILE): the way to edit anything
uv run sieve rm "Name" ["Name"...] delete companies, their filters and their jobs
uv run sieve purge all "Name"      clear a company's raw and clean jobs
uv run sieve purge raw "Name"      clear only its raw jobs
uv run sieve purge clean "Name"    clear only its clean jobs
(purge keeps the company. The next refresh/full, or starting the server, rebuilds
clean jobs from raw.)
"""

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import psycopg
import uvicorn

from backend import config, database


def ensure_database() -> None:
    where = f"{config.DB_CONNECT.get('host', 'this machine')}/{config.DB_NAME}"
    try:
        if database.setup():
            print(f"Created database {config.DB_NAME!r}")
    except psycopg.Error as e:
        sys.exit(
            f"Can't use Postgres at {where}:\n  {e}\n"
            "Check that Postgres is running and that .env is right."
        )
    print(f"Postgres OK ({where})")


def _source_hash() -> str:
    """Changes when anything the page is built from changes."""
    web = config.FRONTEND_DIR
    files = [p for d in ("src", "public") for p in (web / d).rglob("*") if p.is_file()]
    files += [
        web / name for name in ("index.html", "package-lock.json", "vite.config.ts")
    ]
    digest = hashlib.sha256()
    for path in sorted(files):
        if path.name != ".DS_Store" and path.exists():
            digest.update(path.relative_to(web).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_web_page() -> None:
    """Install npm packages and build the page, only when something changed."""
    web = config.FRONTEND_DIR
    built = config.FRONTEND_DIST / "index.html"
    stamp = config.FRONTEND_DIST / ".source-hash"
    wanted = _source_hash()
    if built.exists() and stamp.exists() and stamp.read_text() == wanted:
        return
    try:
        npm = shutil.which("npm")
        if not npm:
            raise FileNotFoundError("npm not found (install Node.js)")
        lock_hash = hashlib.sha256((web / "package-lock.json").read_bytes()).hexdigest()
        installed = web / "node_modules" / ".lock-hash"
        if not installed.exists() or installed.read_text() != lock_hash:
            print("Installing web packages...")
            subprocess.run([npm, "ci"], cwd=web, check=True)
            installed.write_text(lock_hash)
        print("Building the web page...")
        subprocess.run([npm, "run", "build"], cwd=web, check=True)
        stamp.write_text(wanted)
    except (OSError, subprocess.CalledProcessError) as e:
        if not built.exists():
            sys.exit(f"Couldn't build the web page: {e}")
        print(f"Couldn't rebuild the web page ({e}). Using the last build.")


def addresses() -> list[str]:
    """Where to point a browser."""
    if config.WEB_HOST != "0.0.0.0":
        return [config.WEB_HOST]
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # sends nothing, just picks an interface
            found.append(s.getsockname()[0])
        except OSError:
            pass
    return [*found, socket.gethostname(), "localhost"]


def serve() -> None:
    ensure_web_page()
    # imported late: the server looks for the built page when it loads
    from backend.web.server import app

    print("\nSieve is at:")
    for address in addresses():
        print(f"  http://{address}:{config.WEB_PORT}")
    print("Ctrl+C to stop\n", flush=True)
    uvicorn.run(
        app,
        host=config.WEB_HOST,
        port=config.WEB_PORT,
        log_level="warning",
        timeout_graceful_shutdown=2,
    )


# --- keeping the orgs and the database in step -------------------------------


def _find(name: str) -> str | None:
    """The org's name as we have it, from the orgs table or the saved jobs."""
    wanted = name.casefold()
    listed = [o["name"] for o in database.load_orgs()]
    match = next(
        (n for n in [*listed, *database.raw_counts()] if n.casefold() == wanted), None
    )
    if match is None:
        print(f"No company called {name!r}")
    return match


def _confirmed(question: str) -> bool:
    if input(f"{question} [y/N] ").strip().lower() == "y":
        return True
    print("Nothing was deleted.")
    return False


def remove(names: list[str]) -> None:
    """Delete one or more companies. One yes covers them all."""
    matches: list[str] = []
    for name in names:
        match = _find(name)
        if match and match not in matches:
            matches.append(match)
    if not matches:
        return
    counts = database.raw_counts()
    jobs = sum(counts.get(m, 0) for m in matches)
    if len(matches) == 1:
        question = f"Delete {matches[0]}, its filters and {jobs} saved jobs?"
    else:
        question = f"Delete {', '.join(matches)}, their filters and {jobs} saved jobs?"
    if not _confirmed(question):
        return
    for match in matches:
        database.delete_org(match)
        # an org that was already gone from the table can still have jobs left
        database.delete_raw_for(match)
        database.delete_clean_for(match)
        print(f"Deleted {match}.")


def purge(what: str, name: str) -> None:
    """Clear an org's jobs but keep the org. The next refresh or full pull fills raw
    back in, and rebuilds clean from raw."""
    if not (match := _find(name)):
        return
    label = "raw and clean" if what == "all" else what
    if not _confirmed(f"Clear the {label} jobs for {match}?"):
        return
    if what in ("all", "raw"):
        print(f"Cleared {database.delete_raw_for(match)} rows from jobs_raw.")
    if what in ("all", "clean"):
        print(f"Cleared {database.delete_clean_for(match)} rows from jobs_clean.")


def _cell(value: object) -> str:
    return "NULL" if value is None else str(value).replace("\n", " ")


def _show(result: database.Result) -> None:
    """Print one statement's result: a table for rows, a line for everything else."""
    if not result.columns:
        n = result.rowcount
        print("OK" if n < 0 else f"{n} row{'s' * (n != 1)} changed")
        return
    rows = [[_cell(v) for v in row] for row in result.rows]
    widths = [
        max([len(name)] + [len(row[i]) for row in rows])
        for i, name in enumerate(result.columns)
    ]
    print(
        "  ".join(
            n.ljust(w) for n, w in zip(result.columns, widths, strict=True)
        ).rstrip()
    )
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths, strict=True)).rstrip())
    print(f"({len(rows)} row{'s' * (len(rows) != 1)})")


def sql(statement: str | None, file: Path | None) -> None:
    """Run SQL in one transaction: if any statement fails, none of them stick."""
    if bool(statement) == bool(file):
        sys.exit("sql: give a statement or -f FILE, not both and not neither")
    try:
        text = file.read_text(encoding="utf-8") if file else statement
    except OSError as e:
        sys.exit(f"Can't read {file}: {e.strerror}")
    try:
        for result in database.run_sql(text):
            _show(result)
    except psycopg.Error as e:
        sys.exit(f"SQL error, nothing was changed:\n  {e}")


SQL_EXAMPLES = """examples:
  uv run sieve sql "SELECT * FROM orgs"
  uv run sieve sql "UPDATE orgs SET enabled = false WHERE name = 'Ramp'"
  uv run sieve sql "INSERT INTO filters VALUES ('', 'title', 'Staff')"
  uv run sieve sql -f fix.sql
Several statements in one call run as one transaction. jobs_clean is rebuilt from
jobs_raw on the next refresh or when the server starts."""


def main() -> None:
    parser = argparse.ArgumentParser(prog="sieve")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("refresh", help="pull new jobs once and exit")
    sub.add_parser("full", help="pull everything again once and exit")
    sub.add_parser("orgs", help="list the companies")
    query = sub.add_parser(
        "sql",
        help="run SQL, the way to add, change or remove anything",
        epilog=SQL_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    query.add_argument("statement", nargs="?", help="the SQL to run, in quotes")
    query.add_argument("-f", "--file", type=Path, help="run the SQL in this file")
    rm = sub.add_parser("rm", help="delete companies, their filters and their jobs")
    rm.add_argument("names", nargs="+", metavar="name")
    clear = sub.add_parser("purge", help="clear a company's jobs but keep the company")
    clear.add_argument("what", choices=["all", "raw", "clean"])
    clear.add_argument("name")
    args = parser.parse_args()

    code = 0
    try:
        ensure_database()
        match args.command:
            case "refresh" | "full":
                from backend.pipeline import pull

                pull.run(full=args.command == "full")
            case "orgs":
                database.export_orgs()
            case "sql":
                sql(args.statement, args.file)
            case "rm":
                remove(args.names)
            case "purge":
                purge(args.what, args.name)
            case _:
                serve()
    except KeyboardInterrupt:
        print("\nStopped")
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
        code = 0 if e.code is None else e.code if isinstance(e.code, int) else 1
    except Exception:
        import traceback

        traceback.print_exc()
        code = 1
    # exit right away, even if a pull is still running in the background
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
