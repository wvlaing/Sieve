DELETE FROM jobs_clean WHERE lower(org_name) = lower(%s)
