# SQL scripts

Run order in the Supabase SQL Editor:

1. `04_final_schema.sql` - final 3NF tables and ETL control tables
2. `05_etl.sql` - idempotent ETL (run it twice: the second run must insert 0 and update 0)
3. `06_is_meal.sql` - the `is_meal` flag and `refresh_is_meal()` (see `05b_etl_is_meal_step.sql` to call it from the ETL)
4. `03_queries.sql` - the five analysis queries
5. `07_advanced_queries.sql` - indexes with EXPLAIN before/after, the materialized view `mv_meal_minutes`,
   LATERAL and other analysis queries (results: `docs/advanced_sql_results.md`). Adds indexes and one
   materialized view; changes no table and no row

**Files still to add to this folder:** `03_queries.sql`, `04_final_schema.sql` and `05_etl.sql` are the
versions already verified on Supabase. They are in the team's project context doc (Appendices B, C and D).
Export the doc as Markdown and copy each code block into its own file here. In `04_final_schema.sql`, add
`is_meal boolean not null default true` to the `menu_item` table.

Conventions: comments and output aliases in English; scripts stay re-runnable
(`create ... if not exists`, `ON CONFLICT`); tell the team before changing a table.
