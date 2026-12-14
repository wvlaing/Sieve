-- The starting list of orgs. Orgs that are already there are skipped. seed_orgs()
-- only runs this on an empty table (or when asked for the missing ones), so a
-- deleted org doesn't come back on its own. Edit orgs with plain SQL or the page.
INSERT INTO orgs (name, ats, uri) VALUES
    ('Ramp', 'ashby', 'https://jobs.ashbyhq.com/ramp'),
    ('1Password', 'ashby', 'https://jobs.ashbyhq.com/1password'),
    ('Snowflake', 'ashby', 'https://jobs.ashbyhq.com/snowflake'),
    ('Apple', 'apple', 'https://jobs.apple.com')
ON CONFLICT DO NOTHING
