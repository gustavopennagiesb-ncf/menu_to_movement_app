# Menu to Movement: What Does a Meal Cost in Exercise?

Final project for IDC 5130, Databases for Data Science (New College of Florida, Fall 2026).

**App:** https://menutomovementapp.streamlit.app (live; Big Mac at 70 kg gives 49, 62, 66 and 132 minutes)

The Supabase free plan pauses a project after a week without use, and a paused project makes
every tab say so instead of showing numbers. Open the project once in Supabase before reading
the app, and before recording anything.
**Team:** Gustavo Penna Giesbrecht and teammates (team size to be confirmed with the professor).

### Where to find each part of the work

| Part of the project | Where to look |
|---|---|
| Database design and querying | `sql/04_final_schema.sql` (3NF tables, keys, CHECK constraints), `sql/03_queries.sql` (five analysis queries), `sql/07_advanced_queries.sql` (indexes with `EXPLAIN (ANALYZE, BUFFERS)` before and after, materialized view, LATERAL, eight more queries), results in `docs/advanced_sql_results.md` |
| ETL | `sql/05_etl.sql` (one idempotent script: validate, reject with a reason, load, reconcile), audit tables `etl_rejects` and `etl_step_counts`, section 2 and section 4 below |
| Derived information and accuracy | `calc.py`, `queries.py`, section 2 below, and the verified Big Mac check in section 1 |
| App | `app.py`, `ui.py`, four tabs, 81 tests that run without a database |
| Database selection | Section 3, first bullet |
| Written explanation | This file |

## 1. What did you build?

Menu to Movement answers one question: **how many minutes of exercise does a restaurant meal cost?**
A person picks a restaurant and a menu item, enters their weight, and the app shows how long they would
have to jog, play soccer, walk, or do any activity from a catalog of 1,111 to burn it off:

    minutes = kcal / (MET x weight in kg) x 60

The app has four tabs: **Meal** (result cards and a chart for one item), **Compare chains** (median main dish by
restaurant, in minutes), **Explore** (the reverse question: which meals fit in 30 minutes of jogging?), and
**Data quality** (what the data covers and what was left out). Every number comes from a live query to a PostgreSQL
database on Supabase.

Example (Big Mac, McDonald's, 2018, 70 kg): 49 min of competitive soccer (MET 9.5), 62 min of jogging (7.5),
66 min of casual soccer (7.0), 132 min of walking (3.5). This is the check we run against the database, the
materialized view and the app, and all three agree.

What the database holds after the ETL: 96 restaurants, 37,837 menu items (35,816 meals and 2,021 non-meals),
55,066 item-years and 1,111 activities.

## 2. How does the data become useful information?

| Step | What happens |
|---|---|
| Sources | NYC DOHMH MenuStat historical file (65,219 rows, 49 columns, 2017-2018, 96 chains) and the 2024 Adult Compendium of Physical Activities (1,111 activities with MET values, parsed from the PDF). |
| Load | Both CSVs are imported unchanged into staging tables (`stg_menustat`, `stg_compendium`). |
| Transform (ETL) | One idempotent SQL script (`sql/05_etl.sql`) validates, cleans and loads the final tables. Rows that fail a rule are kept in `etl_rejects` with a reason (`BAD_KEY`, `NON_MEAL_TOPPING`, `DUPLICATE_KEY`, `BAD_CODE`, `MET_OUT_OF_RANGE`). Every run checks that rows read = rows loaded + rows rejected (65,219 = 55,066 + 10,153) and aborts otherwise. Counts per step are stored in `etl_step_counts`. A second run inserts and updates 0 rows. |
| Model (3NF) | `restaurant`, `food_category`, `menu_item` (facts that never change for an item), `item_year` (facts that change by year, such as name and nutrition), and `activity`. Keys, foreign keys and CHECK constraints enforce integrity. |
| Derived information | Minutes of exercise per item and activity (the formula above); median calories by chain; items that fit a time budget; calorie coverage by year; a derived `is_meal` flag that separates real meals from add-ons, substitutions, upgrades and near-zero-calorie drinks (recomputed by `refresh_is_meal()` as the last ETL step, tested by `sql/06_is_meal.sql`). |
| App | Streamlit reads the database live through `st.connection("sql")`, with cached, parameterized queries (`queries.py`), pure calculations (`calc.py`) and all presentation in one file (`ui.py`), themed from `.streamlit/config.toml` with no custom CSS. |

Performance work on the same queries the app runs is in `sql/07_advanced_queries.sql`, with plans and a short
reading of each in `docs/advanced_sql_results.md`: indexing the foreign key to `restaurant` made the item list
about 8 times faster, a partial index matching the meal-view rule (2018, calories present, sorted by calories)
turned the "largest meals under a budget" query from a full scan plus sort into a short index walk, and the
materialized view `mv_meal_minutes` took the top-3-meals-per-restaurant question from 159 ms to 0.80 ms. One
honest finding is recorded there too: after the new calorie index, the planner chose it for that query and made
it *slower*, which is what motivated the view. These plans were measured on a local PostgreSQL 16 loaded with
the same scripts and data; running the script once on Supabase is still open.

## 3. Why did you make the key choices?

- **PostgreSQL on Supabase.** The data is relational (restaurants, items, years, activities) and needs joins,
  window functions, constraints and an idempotent ETL, which PostgreSQL does well; Supabase provides a hosted free
  instance with a session pooler for the app. The derived work leans on features we would otherwise have to write
  by hand: `percentile_cont`, `row_number()`, `FILTER`, `GROUPING SETS`, `LATERAL`, partial and trigram indexes.
- **Items versus item-years.** Names and nutrition change between years for thousands of items, so they live in
  `item_year`; restaurant and category never change for an item, so they live in `menu_item` (third normal form).
- **Restaurants keyed by name.** `Restaurant_ID` is shared by two chains in the source (IDs 28 and 69), so it is not a safe key.
- **Rejects are kept, not dropped.** `etl_rejects` makes every exclusion auditable, and the reconciliation check
  turns the audit into a hard guarantee: if the three numbers stop adding up, the run aborts.
- **NULL calories stay NULL.** About 17% of item-years have no calorie value. Treating them as zero would make the
  meals look free in exercise, so the app hides them and says so. The share shown in the app is read from a live
  query, not written into the text, so it changes if the data is reloaded.
- **`is_meal` by name pattern and calorie floor.** The name in any year counts, because restaurants often drop the
  "Add On" label in a later year. The cost is a few borderline items classified conservatively.
- **Streamlit with no custom HTML or CSS at all.** The look is set once, in `.streamlit/config.toml`, and every
  element on the page is a native Streamlit one, so the cards, tables and charts cannot drift apart: changing the
  accent colour in that one file changes the charts too. `ui.py` holds the three pieces of presentation that are
  ours (how minutes are written, the meal hero, the result cards) and the bar chart, which is drawn with Altair
  rather than `st.bar_chart` because the built-in charts pan and zoom under a scroll, which would rewrite the axis
  in the middle of the demo.
- **A paused database shows a message, not a traceback.** The Supabase free plan pauses a project after a week
  idle, so each tab runs inside `app.guarded()`: a connection failure gives a plain explanation and a "Try again"
  button, a query that fails for another reason only takes down its own tab, and only the exception class name
  reaches the page, because the driver's message can contain the host and the user.

### What the idempotent ETL caught

The best evidence that the ETL works is that it found a problem we did not know about. `refresh_is_meal()` is
byte-identical to the rule committed in `sql/06_is_meal.sql`, but moving it inside `05_etl.sql` ran that committed
rule against the database for the first time. `etl_step_counts` shows run 5 updating 8 rows in the `is_meal` step,
and runs 6, 7 and 8 updating none. The 8 rows are exactly the items matching the "leading `Add `" clause and
nothing else, and 2,021 - 8 = 2,013, the non-meal count in our older notes. So the database had been running an
earlier version of the rule, the script detected the drift on its first pass, corrected it, and then settled: the
step is idempotent from run 6 onward. The 8 items are add-ons by any reading (three salads "for Artisan Pizza",
two gallons of "Add Seasonal Flavor" syrup, "Add Some Surf To Any Entree", "Add a Broiled Petite Lobster Tail",
and "Parmesan Garlic Fries", whose other year is named "Add Parmesan Garlic Fries"), so the rule stayed and the
counts were corrected everywhere. This is what a derived column recomputed on every run is for.

### Alternatives considered

- **A document database (MongoDB or Supabase/Postgres JSONB).** It would have given us a direct landing spot for
  the source's 49 ragged columns, with no schema to declare up front and no migration when a column changes. The
  cost is everything the project is graded on: no foreign keys or CHECK constraints to catch a bad key or a
  negative calorie value, no `percentile_cont`, window functions or `LATERAL` for the derived questions, and the
  idempotent upsert, the reject table and the read = loaded + rejected reconciliation would all become application
  code we would have to test ourselves. Our data is genuinely relational (an item belongs to one chain and one
  category, and has one row per year), and the flexibility we would buy is flexibility we do not need.
- **A BI tool (Tableau, Power BI or Looker Studio) on top of the same database.** It would have given us charts,
  filters and hosting with almost no code, which is a real saving for the app part. The cost is that the central
  number is not a stored value but a formula with a *user input* in it: weight. The reverse question in the Explore
  tab ("which meals fit 30 minutes of jogging?") is a parameterized query driven by a slider, not a filter on a
  precomputed field. A BI dashboard would also leave us no way to unit test what the page shows; as it is, 61 tests
  run the whole app against fake connections and assert the numbers, with no database needed.
- **Dash instead of Streamlit.** Dash would have given finer control over layout and explicit control over what
  re-runs, through callbacks. The cost is noticeably more code for the same four tabs: Streamlit gave us tabs, the
  shared weight slider in the sidebar, and `st.connection("sql")` with per-query `ttl` caching out of the box, and
  it deploys from this repository with a secrets panel. The look is a theme file plus native components, so there
  is no hand-written CSS to keep in step with it.
- **Storing the minutes versus computing them on read.** Storing minutes for every item and every activity would
  make the app a pure lookup, but minutes depend on the user's weight and on 1,111 activities: the full cross
  product is about 23 million rows for one weight, which the free plan will not hold, and any stored table has to
  fix a weight. So minutes stay derived: `calc.minutes_needed` computes them in the app, and SQL computes them when
  the question is an aggregate. We took the middle option exactly where it pays, in `mv_meal_minutes`, which stores
  minutes for the four default activities at a 70 kg reference and rescales with `minutes = minutes_70kg x 70 /
  weight`, since the formula is linear in 1/weight. That is what made the top-N-per-restaurant query 0.80 ms
  instead of 159 ms, at about 82,000 rows instead of 23 million.
- **`is_meal` as a stored column versus a filter repeated in every query.** The rule is a regular expression plus a
  calorie floor; we could have pasted it into each query or wrapped it in a view. Storing it on `menu_item` keeps
  the rule in one place, lets the app filter on a plain boolean, and lets the ETL *report how many rows the rule
  changed* — which is the only reason we noticed the drift described above. The cost of a stored derived column is
  that it can go stale, and the answer to that is to recompute it on every ETL run, which is what the last step of
  `05_etl.sql` does.

### Limitations

- The formula is a gross estimate (resting energy is not subtracted) and the Compendium covers ages 19-59.
- The menu data is from 2017-2018. Starbucks has 3,849 items in 2017 and 655 in 2018, so years are not compared for that chain.
- About 17% of item-years have no calorie value; 2,021 of 37,837 items (5.3%) are excluded as non-meals.
- Some source values are impossible (for example protein above what the calories allow); derived queries filter them.
- The Compendium PDF lists 1,114 activities and 1,111 were parsed.
- The Supabase free plan has no backups and pauses an idle project, and Row Level Security is still unrestricted.

## Run it locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                      # 61 unit and app tests (no database needed)
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# edit .streamlit/secrets.toml with your Supabase session-pooler values (never commit it)
streamlit run app.py
```

Never commit credentials. `.streamlit/secrets.toml`, `.env` and `.venv/` are in `.gitignore`;
on Streamlit Community Cloud the same values go in the app's **Secrets** panel.

To build the database from scratch, import the two CSVs in `data/` into the staging tables
`stg_menustat` and `stg_compendium`, then run the scripts in the order given in `sql/README.md`.

## Repository layout

```
app.py              layout and tabs, plus the guard that replaces a traceback with a message
calc.py             pure formulas (tested)
queries.py          all SQL used by the app, parameterized (tested)
ui.py               presentation: how minutes are written, the hero, the result cards, the bar chart
tests/              pytest tests, including app tests with a fake database
sql/                03 queries, 04 schema, 05 ETL, 06 is_meal tests, 07 advanced SQL, README with the run order
data/               source CSVs, the Compendium PDF, and a README describing them
docs/               team context, status, advanced SQL results, design and implementation plan
.streamlit/         theme config and the secrets example (the real secrets file is never committed)
requirements.txt    dependencies
CLAUDE.md           project context for Claude (and teammates): rules, architecture, how to contribute
```
