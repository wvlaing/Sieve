-- one org's new name, everywhere the name is used: its jobs (raw and clean) and its filters.
-- Every part of a WITH runs, used or not, and they all see the same snapshot.
WITH
clean   AS (UPDATE jobs_clean SET org_name   = %(new)s WHERE lower(org_name)   = lower(%(old)s)),
raw     AS (UPDATE jobs_raw   SET org_name   = %(new)s WHERE lower(org_name)   = lower(%(old)s)),
filters AS (UPDATE filters    SET applies_to = %(new)s WHERE lower(applies_to) = lower(%(old)s)),
renamed AS (UPDATE orgs       SET name       = %(new)s WHERE lower(name)       = lower(%(old)s) RETURNING 1)
SELECT COUNT(*) FROM renamed
