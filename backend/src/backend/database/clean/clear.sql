-- one writer at a time; the web page can still read the old rows meanwhile
LOCK TABLE jobs_clean IN EXCLUSIVE MODE;
DELETE FROM jobs_clean;