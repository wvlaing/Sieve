-- one org and everything of its: its jobs (raw and clean) and its filters.
-- Every part of a WITH runs, used or not, and they all see the same snapshot.
WITH
clean   AS (DELETE FROM jobs_clean WHERE lower(org_name)   = lower(%(name)s)),
raw     AS (DELETE FROM jobs_raw   WHERE lower(org_name)   = lower(%(name)s)),
filters AS (DELETE FROM filters    WHERE lower(applies_to) = lower(%(name)s)),
gone    AS (DELETE FROM orgs       WHERE lower(name)       = lower(%(name)s) RETURNING 1)
SELECT COUNT(*) FROM gone
