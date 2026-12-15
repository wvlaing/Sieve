-- Times are TIMESTAMPTZ: Postgres keeps the exact moment and the Python side
-- decides the clock (UTC for raw, Eastern for clean, see models.CleanJob).

CREATE TABLE IF NOT EXISTS jobs_raw (
    ats        TEXT NOT NULL,
    org_name   TEXT NOT NULL,
    role_id    TEXT NOT NULL,
    title      TEXT NOT NULL,
    url        TEXT,
    locations  TEXT[] NOT NULL,
    posted     TIMESTAMPTZ NOT NULL,
    seen       TIMESTAMPTZ NOT NULL,
    workplace  TEXT NOT NULL,
    PRIMARY KEY (org_name, role_id)
);

CREATE TABLE IF NOT EXISTS jobs_clean (
    ats        TEXT NOT NULL,
    org_name   TEXT NOT NULL,
    role_id    TEXT NOT NULL,
    title      TEXT NOT NULL,
    posted     TIMESTAMPTZ NOT NULL,
    seen       TIMESTAMPTZ NOT NULL,
    url        TEXT,
    places     TEXT[] NOT NULL,
    workplace  TEXT NOT NULL,
    PRIMARY KEY (org_name, role_id)
);

-- the companies we pull from. `uri` is the board's public page, for example
-- https://jobs.ashbyhq.com/ramp; each adapter takes what it needs from it, and a
-- query on it carries that board's own filters (see the adapters).
-- `name` is what jobs_raw.org_name refers to, so renaming one makes its jobs look new.
-- `enabled` false hides a company's jobs and leaves it out of the page's refresh
-- button (a full pull still reads it). `pull_seconds` is how long its last pull took.
CREATE TABLE IF NOT EXISTS orgs (
    name         TEXT PRIMARY KEY,
    ats          TEXT NOT NULL,
    uri          TEXT NOT NULL,
    enabled      BOOLEAN NOT NULL DEFAULT TRUE,
    pull_seconds REAL
);
-- an orgs table made before those last two columns
ALTER TABLE orgs ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE orgs ADD COLUMN IF NOT EXISTS pull_seconds REAL;

-- what you don't want to see, edited on the page's Filters tab. `applies_to` is an
-- org's name, or '' for every company. `kind` is one of:
--   title     a word that, anywhere in a title, hides the job
--   exact     a whole title to hide
--   location  a place to leave out of a job's locations (no places left = hidden)
CREATE TABLE IF NOT EXISTS filters (
    applies_to TEXT NOT NULL,
    kind       TEXT NOT NULL,
    keyword    TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS filters_once
    ON filters (applies_to, kind, lower(keyword));

-- the page's settings (gear icon), one row per setting: days_shown, page_size.
-- A setting with no row uses its default from config.py.
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
