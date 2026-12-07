# Menu to Movement: What Does a Meal Cost in Exercise?

Final project for IDC 5130, Databases for Data Science (New College of Florida, Fall 2026).

**App (final version, Dash):** https://menu-to-movement.onrender.com (live; Big Mac at 70 kg gives 49, 62, 66 and 132 minutes)
**First version (Streamlit, four tabs, kept running):** https://menutomovementapp.streamlit.app

Two free hosting plans sit between you and the numbers, and both can make the first visit slow or empty:
the Render plan puts the Dash app to sleep when nobody has used it for a while (the first page takes
about a minute to wake), and the Supabase free plan pauses a database after a week without use, in which
case every tab says so instead of showing numbers. If the page is slow, wait a minute; if it says the
database is paused, open the project once in Supabase.
**Team:** Gustavo Penna Giesbrecht and teammates (team size to be confirmed with the professor).

### Where to find each part of the work

| Part of the project | Where to look |
|---|---|
| Database design and querying | `sql/04_final_schema.sql` (3NF tables, keys, CHECK constraints), `sql/03_queries.sql` (five analysis queries), `sql/07_advanced_queries.sql` (indexes with `EXPLAIN (ANALYZE, BUFFERS)` before and after, materialized view, LATERAL, eight more queries), results in `docs/advanced_sql_results.md` |
| ETL | `sql/05_etl.sql` (one idempotent script: validate, reject with a reason, load, reconcile), audit tables `etl_rejects` and `etl_step_counts`, section 2 and section 4 below |
| Derived information and accuracy | `calc.py`, `queries.py`, section 2 below, and the verified Big Mac check in section 1 |
| App | `app_dash.py` (layout and wiring), `dash_views.py` (what each tab shows), `dash_data.py` (connection), `assets/style.css`; the first Streamlit version is `app.py` and `ui.py`. 193 tests run without a database |
| Database selection | Section 3, first bullet |
| Written explanation | This file |

## 1. What did you build?

Menu to Movement answers one question: **how many minutes of exercise does a restaurant meal cost?**
A person picks a restaurant and a menu item, enters their weight, and the app shows how long they would
have to jog, play soccer, walk, or do any activity from a catalog of 1,111 to burn it off:

    minutes = kcal / (MET x weight in kg) x 60

The final app (Dash) has five tabs:

- **Meal.** One item at a time, with a large headline number and cards and a chart for other activities.
  The reader can also build **a whole order**: add several items to a tray and see the total minutes, the
  walking distance, and what is in it (sodium, fat, fiber, protein and sugar, with the share of an adult's
  daily value). A food that is on no menu (a drink bought at a shop, say) can be typed in from its label and
  joins the order; if the reader chooses, it is sent for review and, once approved, appears in a shared list.
- **Compare chains.** The median main dish of each restaurant, in minutes.
- **Explore.** The reverse question: which meals fit in 30 minutes of jogging?
- **What changed.** How menus moved between 2017 and 2018, by chain and by item, with the probable
  serving-size changes listed openly instead of hidden in the averages.
- **Data quality.** What the data covers and what the ETL left out, and why.

Every number comes from a live query to a PostgreSQL database on Supabase, except a food the reader typed in,
which is shown as "your own food" and is the reader's own number.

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
| Derived information | Minutes of exercise per item and activity (the formula above); the total of an order, with walking distance and the share of daily value for five nutrients; median calories by chain; items that fit a time budget; calorie coverage by year; the change of each item between 2017 and 2018; a derived `is_meal` flag that separates real meals from add-ons, substitutions, upgrades and near-zero-calorie drinks (recomputed by `refresh_is_meal()` as the last ETL step, tested by `sql/06_is_meal.sql`). |
| App | Dash reads the database live. All SQL is in `queries.py` (bound parameters, cached by `ttl`), the formulas are in `calc.py`, what each tab shows is in `dash_views.py`, and `app_dash.py` only wires components to callbacks. `dash_data.py` gives `queries.py` the one method it needs, so the same queries ran unchanged under Streamlit. |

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
- **Dash for the final app.** We built the first version in Streamlit (four tabs, no custom CSS) and moved to Dash
  to get control Streamlit does not give: a layout of our own, a shopping-tray interaction whose state lives in
  the browser, and callbacks that re-run only what changed. The code is split so the move cost little: SQL stays
  in `queries.py` and formulas in `calc.py` (both unchanged by the move), each tab's content is a pure function
  in `dash_views.py` that takes a connection and returns components (so it can be tested without a browser), and
  the callbacks in `app_dash.py` are thin. The look is one stylesheet, `assets/style.css`, whose colours are the
  same values the charts use.
- **A paused or unreachable database shows a message, not a traceback.** Each tab is built inside `safe()`: a
  connection failure gives a plain explanation, a query that fails for another reason only takes down its own tab,
  and only the exception class name reaches the page, because the driver's message can contain the host and the
  user. After the server refuses our credentials once, the connection stops retrying (the pooler blocks clients that
  keep trying) until the page is reloaded.
- **Database credentials live in the host, never in the repository.** The Dash app reads five separate
  environment variables (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`), or the same local
  `.streamlit/secrets.toml` the first version used. They are never one connection string, because pasting a whole
  URI into the password field was a mistake we made once.

### How the newer parts of the app work

**An order and its nutrients.** The tray is a list of item ids kept in the browser session. One query
(`queries.tray_items`) reads the distinct items; the page repeats a row for each time it was added. Nutrients
are summed by `calc.tray_nutrients`, which never counts a missing value as zero: it counts the item as "not
counted" for that nutrient and says so in the last column. A protein value that is impossible for its calories
(`protein * 4 > calories`) is left out the same way. Sugar has no share of a daily value, because the source
column is total sugar and the FDA value is for added sugar.

**What changed, 2017 to 2018.** A self-join of `item_year` pairs each item with itself in the two years. Of
13,577 items with calories in both years (Starbucks left out), 8,553 did not change, 2,494 went up, 2,530 went
down and 2,105 moved by 50 kcal or more. The naive comparison is dominated by serving-size changes (an item
listed at a different size in the second year), so a pair whose larger value is at least three times the
smaller is treated as a probable serving-size change (94 pairs) and listed on the page, not averaged. The
four judgement calls (3 times, 50 kcal, 20 items needed per chain, Starbucks left out) are constants in
`queries.py` and are printed on the page. A change here is a change in the menu data, not a claim about what
anyone ate.

**Foods typed in by the reader.** A food from a label (name, calories, and optional sodium, fat, fiber and
protein) is kept in the browser session and counts like any item; a blank nutrient stays blank. If the reader
ticks "share", it is sent to a separate table, `user_food` (`sql/08_user_food.sql`), as `pending`. Nothing
reads a pending row, and only the owner can approve one, with an `update`. The table has CHECK limits (calories
between 0 and 5,000, name 1 to 60 characters, no negative values), one row per name and calories, row level
security with no policy (so Supabase's public API cannot reach it), and the app refuses more than 30 new
submissions an hour in total. It touches no existing table, so the reconciliation above is unchanged. We ran
this script against a local PostgreSQL 16 (it runs twice without error, pending rows are hidden, approved rows
appear, the limits and the hourly cap hold, and a name that looks like SQL is stored as plain text) and the
table in Supabase matches the script.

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
  precomputed field. A BI dashboard would also leave us no way to unit test what the page shows; as it is, 193 tests
  run the whole app against fake connections and assert the numbers, with no database needed.
- **Streamlit versus Dash.** Streamlit gave us the first working app quickly: tabs, a shared weight slider,
  `st.connection("sql")` with per-query `ttl` caching, and a deploy from this repository with a secrets panel,
  with no hand-written CSS. Its limits showed when we wanted an order that persists while the reader changes
  tabs, a layout of our own, and a result that is the centre of the page instead of one block in a column.
  Dash costs more code (callbacks, an explicit connection class, a stylesheet) and a host of its own: it runs on
  Render's free plan, which sleeps when idle. We kept the Streamlit app running as the first version, and
  `queries.py` and `calc.py` serve both.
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

### Related work, and what is different here

Tools that turn calories into exercise minutes already exist, so the conversion alone is not what sets this
project apart (all pages read in December 2026). NutriScan's "Burn It Off" calculator
(https://nutriscan.app/calculators/burn-it-off-calculator) lets a reader pick from 78 restaurant menus and returns
minutes of walking, running and cycling; its page states MET values from the 2011 Compendium and does not say
how old the menu data is. Fitness Volt's calculator (https://fitnessvolt.com/time-to-burn-calories-eaten/) uses the
2024 Compendium but has no restaurant data and subtracts resting energy, so its minutes are longer than ours for
the same meal. SparkCalc's junk-food converter covers 15 generic foods. Mainstream trackers such as MyFitnessPal
and Cronometer log exercise separately from food. We did not find a tool that combines a documented open dataset
of 96 chains, an audited load (what was rejected and why), a year-over-year view of the same menus, and a formula
and source shown on the page. That is a statement about what we found, not proof that none exists.

Whether showing exercise next to calories changes what people order is not settled. A systematic review of
physical-activity calorie-equivalent labels found no significant difference between minute-based labels and plain
calorie labels (Seyedhamzeh et al. 2018, https://pmc.ncbi.nlm.nih.gov/articles/PMC6137736), and one experiment found minutes,
miles and calories-only labels did not differ from each other (Antonelli and Viera 2015,
https://pmc.ncbi.nlm.nih.gov/articles/PMC4519110). We therefore present the app as a way to understand a meal, not as
a nudge that works, and we make no claim about behaviour. The same literature is why we avoid language such as
"earn" or "burn off", streaks and daily targets: an eating-disorder charity, Beat, cautions that exercise-calorie
labels may trigger compulsive exercise (https://www.beateatingdisorders.org.uk/news/exercise-calorie-labelling/).

### Limitations

- The formula is a gross estimate: a MET value includes the 1 MET the body spends at rest anyway. A net estimate,
  minutes = kcal / ((MET - 1) x kg) x 60, gives longer times, and the difference is large for gentle activities:
  at 3.5 MET (walking) the gross minutes are about 29% shorter than the net ones (our arithmetic, not a published
  figure). The Compendium says its values do not reflect an individual's exact energy use, and covers adults of
  mean age 19-59 (Herrmann et al. 2024, https://pmc.ncbi.nlm.nih.gov/articles/PMC10818145). Read every result as "about".
- The menu data is from 2017-2018. Starbucks has 3,849 items in 2017 and 655 in 2018, so years are not compared for that chain.
- About 17% of item-years have no calorie value; 2,021 of 37,837 items (5.3%) are excluded as non-meals.
- Some source values are impossible (for example protein above what the calories allow); derived queries filter them.
- The Compendium PDF lists 1,114 activities and 1,111 were parsed.
- Foods typed in by a reader are the reader's own numbers: the app checks only that they are plausible, not that
  they match a real label. A shared food is checked by hand by the owner before anyone else sees it.
- The Supabase free plan has no backups and pauses an idle project, and Row Level Security is still unrestricted on
  the original tables (it is on, with no policy, for `user_food`). The Render free plan sleeps when idle.
- `05_etl.sql` is correct on today's data, but an audit found five places that would fail on other data (for
  example a rejected row whose key repeats, or a NULL key); they are listed in `docs/STATUS.md` and left unchanged
  because the script is verified and graded.

## Run it locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dash.txt
python -m pytest -q                      # 193 unit and app tests (no database needed)
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# edit .streamlit/secrets.toml with your Supabase session-pooler values (never commit it)
python app_dash.py                       # the final app, at http://127.0.0.1:8050
```

The first version (Streamlit) runs with `pip install -r requirements.txt` and `streamlit run app.py`.
Hosting the Dash app on Render is described in `docs/DEPLOY_DASH.md` (`gunicorn app_dash:server`, with
`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` and `DB_NAME` set in Render).

Never commit credentials. `.streamlit/secrets.toml`, `.env` and `.venv/` are in `.gitignore`;
on Streamlit Community Cloud the same values go in the app's **Secrets** panel, and on Render in its environment settings.

To build the database from scratch, import the two CSVs in `data/` into the staging tables
`stg_menustat` and `stg_compendium`, then run the scripts in the order given in `sql/README.md`.

## Repository layout

```
app_dash.py         the final app: layout and callbacks only
dash_views.py       what each tab shows, as functions that take a connection (tested)
dash_data.py        the database connection: environment variables or secrets file, a small cache, a brake after a refusal
assets/style.css    the whole look of the Dash app
calc.py             pure formulas (tested)
queries.py          all SQL used by the app, parameterized (tested)
shared.py           labels and helpers used by both versions
app.py, ui.py       the first version of the app, in Streamlit
tests/              pytest tests, including app tests with a fake database
sql/                03 queries, 04 schema, 05 ETL, 06 is_meal tests, 07 advanced SQL, 08 shared foods, README with the run order
data/               source CSVs, the Compendium PDF, and a README describing them
docs/               team context, status, advanced SQL results, deploy guide, video script, design specs and plans
.streamlit/         theme config for the first version and the secrets example (the real secrets file is never committed)
render.yaml         the Render blueprint for the Dash app
requirements.txt    dependencies of the Streamlit version
requirements-dash.txt  dependencies of the Dash version
CLAUDE.md           project context for Claude (and teammates): rules, architecture, how to contribute
```
