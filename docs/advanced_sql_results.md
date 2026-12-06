# Advanced SQL results (`sql/07_advanced_queries.sql`)

What this covers: indexes with `EXPLAIN (ANALYZE, BUFFERS)` before and after, a materialized view,
three LATERAL queries and eight more analysis queries. The full output of one run (every plan and
every result table) is in [`advanced_sql_output_local.txt`](advanced_sql_output_local.txt).

**Where these numbers come from.** We ran the script on a local PostgreSQL 16.15 loaded with the
same CSVs and the same scripts (`04_final_schema.sql`, `05_etl.sql` twice, `06_is_meal.sql`). The
ETL reproduced the Supabase counts exactly (96 restaurants, 37,837 items, 55,066 item-years,
10,153 rejects, 1,111 activities; second run 0 inserted, 0 updated) and the Big Mac check gives
49, 62, 66 and 132 minutes. `is_meal` gave 35,816 meals locally against 35,824 on Supabase at the
time, a difference of 8 items. That gap is now closed, and the local number was the right one: the
Supabase value came from an older manual run of the rule, and recomputing the flag inside the ETL
brought it to 35,816 as well (see "What the idempotent ETL caught" in the README). Building the
database from the committed scripts had already produced the correct count. Times are the median
of five runs with JIT off. On Supabase the times will be
different, but the plan shapes and buffer counts should be very close. **To do:** run the script
once in the Supabase SQL Editor and paste the four "after" plans into the PR. The local run went
through `psql -f`, which commits each statement on its own; the script has since been changed so
that the same run works in the SQL Editor, which submits everything as one transaction (see the
note on `CONCURRENTLY` below).

## 1. Indexes: before and after

| Query (from `queries.py`) | Index added | Before | After | Shared buffers before → after |
|---|---|---|---|---|
| P1 `list_items` (one restaurant's 2018 meals) | `menu_item (restaurant_id)` | 4.6 ms | 0.56 ms | 1,073 → 879 |
| P2 `items_within_budget` (50 largest meals ≤ 500 kcal) | partial `item_year (calories desc, menu_item_id) where year = 2018 and calories > 0` | 9.9 ms | 0.79 ms | 2,249 → 800 |
| P3 `search_activities` (`ilike '%jog%'`) | GIN trigram on `activity_description` | 0.55 ms | 0.05 ms | 15 → 6 |
| P4 top 3 meals per restaurant (LATERAL, base tables) | (the two above) | 159 ms | 329 ms (worse) | 116,082 → 946,932 |
| P4 rewritten on the materialized view (L1) | `mv_meal_minutes (activity_code, restaurant_name, calories desc)` | 159 ms | **0.80 ms** | 116,082 → 599 |

**P1.** Before, PostgreSQL read all 37,837 rows of `menu_item` (sequential scan) to find the 334
McDonald's meals, because PostgreSQL does not index foreign keys on its own. After, a bitmap index
scan on `idx_menu_item_restaurant` goes straight to them. About 8 times faster.

**P2.** Before, it scanned all of `item_year` (parallel sequential scan), kept about 14,500 rows under
500 kcal and sorted them to return 50. After, it walks the partial index from 500 kcal downward and
stops after 174 index entries: no full scan and no big sort. The index only holds 2018 rows with
calories (21,207 of 55,066), the same filter the app always uses, so it is also smaller.

**P3.** `ilike '%jog%'` starts with a wildcard, so a normal B-tree index cannot help. The trigram
index can. The table has only 1,111 rows, so the gain is small in absolute terms; we keep it because
the activity search runs on every key press in the Explore tab.

**P4: the planner chose the new index and got slower.** After adding the calorie index, the planner
walks it from the top for each restaurant, expecting to find that restaurant's 3 biggest meals after
a few dozen rows (it assumes the 96 restaurants are spread evenly). In reality it reads about 2,500
rows per restaurant (242,996 lookups in total), so the query took twice as long. Another index on
the base tables cannot fix this, because the filter (restaurant, in `menu_item`) and the sort
(calories, in `item_year`) are in different tables. The materialized view puts both in one row, so a
composite index answers "top 3 of this restaurant" with one short index scan per restaurant:
**0.80 ms, about 200 times faster than the original.** This is why L1 reads from the view.

## 2. Materialized view `mv_meal_minutes`

One row per 2018 meal (calories > 0, `is_meal`) and per default activity of the app (competitive
soccer, casual soccer, jogging, walking): 20,474 meals × 4 = 81,896 rows locally. It stores the
minutes for a 70 kg person; for any weight, `minutes = minutes_70kg × 70 / weight` because the
formula is linear in 1/weight. We did not cross all 1,111 activities (about 23 million rows), which
is too large for the Supabase free plan.

- Checks in the script: row count equals meals × 4, and the Big Mac gives 49, 62, 66 and 132 minutes.
- A unique index on `(menu_item_id, activity_code)` allows `refresh materialized view concurrently`,
  so the app can keep reading while it refreshes. It should be refreshed after each ETL run.
  **The `CONCURRENTLY` form has to be submitted on its own.** PostgreSQL rejects it inside a
  transaction, a function or a multi-command string, and the Supabase SQL Editor sends the whole
  buffer as one transaction, as does the `do $etl$ ... $etl$` block in `05_etl.sql`. So the script
  itself uses the plain `refresh materialized view`, which is transaction-safe, and the
  `CONCURRENTLY` form is a separate statement for whoever refreshes the view after an ETL run.
  The view is also dropped and recreated rather than created with `if not exists`: with
  `if not exists` an edited definition is skipped silently and the refresh re-runs the old one,
  so the view would answer by a stale meal rule while every base-table query used the current one.
- The same per-chain average from the view took 6.4 ms vs 19.6 ms from the base tables (304 vs
  1,599 buffers).

## 3. LATERAL queries

- **L1** Top 3 highest-calorie meals per restaurant, with walking minutes (top-N per group; reads the view).
- **L2** For each default activity, the 5 McDonald's meals that take longest to burn (the outer
  row's MET value is used inside the subquery).
- **L3** "What can I eat for one hour of jogging?": per restaurant, the main dish closest to 525 kcal
  (7.5 MET × 70 kg × 1 h). Uses `LEFT JOIN LATERAL` so chains with no main dish still appear.

## 4. More analysis queries

| | Question | SQL feature |
|---|---|---|
| A1 | Share of mains over 1,000 kcal per chain (Hooters 65.9%, O'Charley's 53.6%) | `FILTER` |
| A2 | Calorie histogram of 2018 meals in 250 kcal bands, with cumulative share (66% are under 500 kcal) | `width_bucket`, window over groups |
| A3 | Average kcal by category for three burger chains, with chain and overall subtotals | `GROUPING SETS`, `grouping()` |
| A4 | Same item, very different calories in 2017 vs 2018 (data quality review list) | `LAG` |
| A5 | Chain ranking by median main-dish calories, with quartile and percent rank | `RANK`, `NTILE`, `PERCENT_RANK` |
| A6 | Kids' meals vs the rest of the menu per chain (no minutes: the Compendium is for adults) | `FILTER`, ratios |
| A7 | Minutes to burn 500 kcal by Compendium heading: fastest, median, slowest activity | `percentile_cont` |
| A8 | Main dish with the most protein per walking minute in each chain | `DISTINCT ON` |

Findings worth flagging to the team: A4 shows clear entry errors in the source (for example
Friendly's "Buttermilk Pancakes w/ Pork Sausage Links" is 8,020 kcal in 2017 and 970 in 2018).

A second finding from this run has since been fixed: the project docs labelled the Big Mac numbers
as "62 casual soccer, 66 jogging", while the query gives 62 for jogging (7.5 MET) and 66 for casual
soccer (7.0 MET). The labels were corrected in commit e44e3af, and the test fakes now carry the real
MET values so a test cannot pass by finding the right number under the wrong activity.
