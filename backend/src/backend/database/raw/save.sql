-- `seen` and `posted` are set when a job is first saved and never change after
-- (a job with no date would otherwise get a later fake one on every pull).
-- A missing workplace never replaces one we already had.
INSERT INTO jobs_raw (ats, org_name, role_id, title, url,
                      locations, posted, seen, workplace)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (org_name, role_id) DO UPDATE SET
    ats       = excluded.ats,
    title     = excluded.title,
    url       = excluded.url,
    locations = excluded.locations,
    workplace = COALESCE(NULLIF(excluded.workplace, ''), jobs_raw.workplace)
