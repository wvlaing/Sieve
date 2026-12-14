-- the tables that exist right now; ensure_tables() compares before and after
SELECT tablename FROM pg_tables WHERE schemaname = current_schema()
