-- nothing comes back when the filter was already there (the unique index ignores case)
INSERT INTO filters (applies_to, kind, keyword) VALUES (%s, %s, %s)
ON CONFLICT DO NOTHING
RETURNING 1
