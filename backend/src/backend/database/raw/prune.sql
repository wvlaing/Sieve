-- Delete jobs posted before the cutoff and return how many went.
WITH gone AS (
    DELETE FROM jobs_raw WHERE posted < %s
    RETURNING 1
)
SELECT COUNT(*) FROM gone
