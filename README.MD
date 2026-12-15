# To do later

## 1. Known flaw (accepted for simplicity): a dropped job can come back

Cleaning starts by deleting jobs older than `MAX_AGE_KEPT_DAYS` (360, in `config.py`)
from `jobs_raw`; `jobs_clean` is rebuilt from what is left. Nothing remembers a
dropped job.

So if a job was 359 days old, gets dropped at 360, and its board then refreshes it and
resets its date, the next pull sees it as brand new and saves it again. It is
technically old, but that is fine for now.

Side effects of the same thing:

- A site that gives no date: `posted` is set to the day we first saw the job. If the
  job is still listed after 360 days it is dropped, saved again on the next pull with a
  fresh date, and lives another 360 days. This repeats for as long as the board lists it.
- A site that returns everything on every pull (Ashby) also returns jobs that are
  already over 360 days old. They are saved, then dropped in the same run's cleaning.
  The pull's "new" count includes them, so it reads high.

If it ever matters: remember dropped ids in a table, and skip them when saving (the
old `jobs_pruned` table did this).

## 2. Later, not now

- Cleaning CLI and workplace considerations.
  - `utils/places.py` still calls the work-style field `work_mode` (the rest of the
    program says `workplace`).
  - `workplace` is currently worked out from the title, the locations and whatever the
    adapter passes in. Not decided how Onsite / Remote / Hybrid should be handled.
- Salary.
- The full job posting (description).

## Small leftovers

- A database made before this change still has an unused `jobs_pruned` table:
  `DROP TABLE IF EXISTS jobs_pruned;`
- `cli.py` is empty.
- Only the Ashby and Apple adapters exist. Orgs with any other `ats` are skipped with
  a message.







## Please note the following
**Apple** assumes job is hybrid (I have a friend there she said it's 3/2 hybrid)