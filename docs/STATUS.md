# Project status (read this before starting any task)

Last updated: Dec 5, 2026, 4:45 PM (ET). Update this file in the same pull request as your work, so nobody repeats it.

## Done

| What | Where | Notes |
|---|---|---|
| Schema (3NF), ETL, 5 queries | verified on Supabase; scripts in the project doc | Second ETL run inserts 0 and updates 0 |
| `is_meal` flag | `sql/06_is_meal.sql` | 35,816 meals, 2,021 non-meals, total 37,837. Recomputed by `refresh_is_meal()` in `05_etl.sql` |
| App redesign (4 tabs, cards, charts, theme) | `app.py`, `ui.py`, `queries.py`, `calc.py`, `.streamlit/config.toml` | 31 tests pass without a database |
| Independent code review of the app, with fixes (36 tests pass) | `app.py`, `queries.py` | Deferred minor items are listed at the end of this file |
| Data and docs in the repo | `data/`, `docs/`, `README.md` (first draft), `CLAUDE.md` | |
| Advanced SQL: indexes with `EXPLAIN (ANALYZE, BUFFERS)` before and after, materialized view `mv_meal_minutes`, 3 LATERAL queries, 8 more queries (Pedri) | `sql/07_advanced_queries.sql`, `docs/advanced_sql_results.md` | Verified on a local PostgreSQL 16 loaded with the same scripts and data. Still to do: run once in the Supabase SQL Editor and paste the plans in the PR |

## In progress

| What | Owner | Notes |
|---|---|---|
| Run `06` and `03` in the Supabase SQL Editor and keep the output | Gustavo | `04` and `05` are done, see below |
| Run `sql/07_advanced_queries.sql` on Supabase; optionally add `refresh materialized view concurrently mv_meal_minutes;` at the end of `05_etl.sql`, and use the new queries in `queries.py` | Pedri | Needs the database owner's approval (adds indexes and one materialized view, no table changes) |

## Done (Dec 6)

- README finished as the final write-up: a table mapping each rubric category to the files that hold it, a
  real "Alternatives considered" section, the ETL drift story as evidence, and the performance numbers.
- Documentation made consistent. `docs/advanced_sql_results.md` still said Supabase had 35,824 meals against
  35,816 locally; that gap is closed and the local figure, built from the committed scripts, was the right one.
  Its note about swapped jogging and casual-soccer labels now records that the fix landed in e44e3af.
  `PROJECT_CONTEXT.md` no longer lists the deleted `05b` snippet, `06_advanced_queries.sql` (it is `07`) or the
  `is_meal` flag as open, and `CLAUDE.md`'s run order now includes `07`.
- Video script: `docs/video_script.md`, 7 minutes with timings, what to show and what to say. The
  required length is not recorded anywhere in our notes, so check the course guide before recording.
- The first deploy came up saying only "The app cannot reach its database". The cause was the Secrets
  panel: `st.connection("sql")` raises `StreamlitAPIException` ("Missing SQL DB connection
  configuration") when there is no `[connections.sql]` section. The app now tells the maintainer exactly
  what to paste and that the section name is plural, with a test that drives that whole path. 61 tests pass.

## Done (Dec 5)

- Small polish from the code review: message when default activities are missing, "Type an activity" in Explore, "<1" instead of "0" minutes on result cards (39 tests pass).
- `03_queries.sql` Q1 verified on Supabase: the Big Mac at 70 kg costs 49 minutes of competitive soccer
  (MET 9.5), 62 jogging (7.5), 66 casual soccer (7.0) and 132 walking (3.5).
- The test fakes now carry those real MET values instead of rounded ones, and the card tests tie each
  number to its own activity. Before, a test asserted that 66 appeared somewhere on the page and called it
  jogging, when 66 is casual soccer: the same mix-up that put wrong labels in the docs (fixed in e44e3af).
- **The non-meal count was 2,013 in our notes and is 2,021.** Nothing broke: `refresh_is_meal()` is
  byte-identical to the version in `06_is_meal.sql`, but putting it inside the ETL ran the committed rule
  against the database for the first time (run 5 updated 8 rows; runs 6, 7 and 8 updated none). The old
  figure came from an earlier manual run, before the `^add\y` clause was part of the rule. Proof: of the
  2,021 non-meals, exactly 8 match that clause and nothing else, and 2,021 - 8 = 2,013. The clause is right
  and `CLAUDE.md` already described it ("a leading `Add `"). The 8 items it catches: three salads "for
  Artisan Pizza", two gallons of "Add Seasonal Flavor" syrup, "Add Some Surf To Any Entree", "Add a Broiled
  Petite Lobster Tail", and "Parmesan Garlic Fries" (270 kcal), whose other year is named "Add Parmesan
  Garlic Fries". None of them is a meal, so the rule stays. The counts were corrected in `CLAUDE.md`,
  `README.md`, `PROJECT_CONTEXT.md`, `06_is_meal.sql` and the test fakes.
- `05_etl.sql` ran on Supabase with the `is_meal` step in it. A repeat run inserts 0 and updates 0 in every
  step, the new one included, and the counts match what was verified before:

  | step | rows_in | inserted | updated | unchanged | rejected |
  |---|---|---|---|---|---|
  | restaurant | 96 | 0 | 0 | 96 | 0 |
  | food_category | 11 | 0 | 0 | 11 | 0 |
  | menu_item | 37,837 | 0 | 0 | 37,837 | 0 |
  | item_year | 55,066 | 0 | 0 | 55,066 | 10,153 |
  | activity | 1,111 | 0 | 0 | 1,111 | 0 |
  | is_meal | 37,837 | 0 | 0 | 37,837 | 0 |

  Reconciliation holds: 55,066 loaded + 10,153 rejected = 65,219 read. The script's own check would have
  aborted the run otherwise. Still to run on Supabase: `06_is_meal.sql` and `03_queries.sql`.
- The share of item-years without a calorie value is now a live number (rule 4): `calc.pct_without_calories`
  derives it from `coverage_by_year`, the Data quality tab shows it as a metric, and the assumptions text
  reads it instead of the hard-coded "about 17%". A test runs the app against different coverage and checks
  the page reports the different share.
- Removed `width="stretch"` from the three `st.plotly_chart` calls. Streamlit 1.50 has no such argument, so
  it reached Plotly and printed a yellow deprecation box above every chart, inside the app. A test now fails
  if any deprecation warning reaches the page. 59 tests pass.
- Fixed the "<1 minute" card, which never worked: `app.py` rounded the value before `ui.py` could test
  it, so a card could read "0 minutes". The cards now take the unrounded value, and the rule is "anything
  above zero that rounds to zero", which also catches exactly 0.5 (Python rounds that down to 0). The
  caption now says "1 minute", not "1 minutes". 54 tests pass.
- The app no longer shows a traceback when the database is unreachable. Each tab is wrapped in
  `app.guarded()`: a paused Supabase project gives a plain message and a "Try again" button, and a query
  that fails for another reason only takes down its own tab. Only the exception class name reaches the
  page, never the message, because psycopg2 puts the host and the user in it; the full error goes to the
  server log. 47 tests pass (8 new).
- `sql/` now holds all five scripts: `03_queries.sql`, `04_final_schema.sql` and `05_etl.sql` were copied from
  Appendices B, C and D of the project doc. `menu_item.is_meal` is part of `04`, and `refresh_is_meal()` moved
  from `06` to `05` so the ETL calls it as its last step (on a fresh database `05` runs before `06`, so the
  function has to be defined in `05`). `06` is now the test script for the flag, and the one-off snippet
  `05b_etl_is_meal_step.sql` was deleted because it is applied. **Not yet run against any database.**

## Not started (pick one, write your name here first)

| What | Suggested owner |
|---|---|
| Run the app against Supabase with your own `secrets.toml` and check: McDonald's, Big Mac, 70 kg gives 49, 62, 66, 132 minutes | Bruno |
| Deploy on Streamlit Community Cloud (Secrets panel) and put the URL in `README.md` | Bruno |
| Verify the formula and units against the Compendium; document assumptions | Juan Maya |
| Review and finish the README write-up (especially "Alternatives considered") | Juan Maya |
| Video script (Dec 6), recording (Dec 7), submit (Dec 8) | Juan Maya |
| Tighten Row Level Security before the final submission | Gustavo |
| Confirm team size (course guide says up to three) with the professor | Gustavo |

## Dates

Feature freeze Dec 7. Video due Dec 8. Final URL and write-up due Dec 11.

## Deferred minor items from the code review (open for anyone, mention it here when you take one)

- Same-name items with the same calories look identical in the item menu; add the category or id to the label.
- Data quality tab: add the Starbucks 2017 vs 2018 limitation (the share without calories is live now).
