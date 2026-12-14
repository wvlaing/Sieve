-- column order matches CleanJob's fields, so it can be built by position
SELECT c.ats, c.org_name, c.role_id, c.title, c.posted, c.seen, c.url,
       c.places, c.workplace, r.title
FROM jobs_clean c JOIN jobs_raw r USING (org_name, role_id)