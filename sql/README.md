# SQL scripts

Run order in the Supabase SQL Editor:

1. `04_final_schema.sql` - final 3NF tables (including `menu_item.is_meal`) and ETL control tables
2. `05_etl.sql` - idempotent ETL (run it twice: the second run must insert 0 and update 0). It defines
   `refresh_is_meal()` and calls it as the last step, so the flag is recomputed on every run
3. `06_is_meal.sql` - tests for the `is_meal` flag (both calls must return 0 right after the ETL)
4. `03_queries.sql` - the five analysis queries
5. `07_advanced_queries.sql` - indexes with EXPLAIN before/after, the materialized view `mv_meal_minutes`,
   LATERAL and other analysis queries (results: `docs/advanced_sql_results.md`). Adds indexes and one
   materialized view; changes no table and no row
6. `08_user_food.sql` - one new table, `user_food`, for foods readers type in from a label and choose to share.
   Rows land as `pending` and show only after the owner approves them (the review statements are at the end of
   the file). Touches no existing table or row. Needed only by the Dash app's "share this food" box; the app
   works without it (the shared list is simply empty)

`03`, `04` and `05` were copied from the team's project context doc (Appendices B, C and D), which holds the
versions verified on Supabase. Two changes were made on the way, both needed by the app:
`menu_item.is_meal` is now part of `04_final_schema.sql`, and `refresh_is_meal()` moved from `06` to `05`
so the ETL can call it (a fresh database runs `04` then `05`, so the function has to exist before the DO block).

Conventions: comments and output aliases in English; scripts stay re-runnable
(`create ... if not exists`, `ON CONFLICT`); tell the team before changing a table.
