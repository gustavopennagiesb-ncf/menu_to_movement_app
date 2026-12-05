# Menu to Movement: app redesign (visual and usability)

Date: 2026-12-04
Owner of the app slice: Bruno (builder); Gustavo is the requester.
Status: draft for approval

## Intent and why

Menu to Movement answers one question: how many minutes of exercise does a restaurant meal cost? The database, ETL and formula are done and verified. The current Streamlit app is a minimal form that returns a table, and it is the weakest part of the project.

The final grade gives 15% to "application usefulness and sizzle". The course guide says acceptable work has "strong visual polish and a carefully designed user experience" and mastery is "exceptional clarity, polish, and usability". The app is also what the video (due Dec 8) will show, so it has to look good on screen.

The requester wants "a nice look with functional tools": the app must look like a product, and every control on screen must do something useful.

## Goals

- First screen shows one big, clear result before any table: the chosen meal and how many minutes of each activity it costs.
- A user can go from opening the app to a result in three actions or fewer (restaurant, item, done; weight and activity have good defaults).
- Four views: Meal, Compare chains, Explore by activity, Data quality.
- Interactive charts (hover shows values), not only tables.
- A consistent look: one accent color, custom theme, readable fonts, cards.
- Every number on screen comes from a live query to Supabase.
- Limitations are visible in the app (missing calories, excluded non-meals, gross formula, 2017-2018 data).

## Non-goals

- No user accounts, saved profiles or writing to the database.
- No mobile-first design (it must not break on a phone, but it is optimized for a laptop screen and screen recording).
- No change to the database schema, ETL or formula.
- No new data sources.

## Anti-goals (failure even if it technically works)

- A pretty app whose numbers are wrong or hide the data issues.
- An app that is slow (each interaction must feel instant; queries are cached with `ttl`).
- Custom CSS or HTML that breaks the app when Streamlit updates or when it is deployed.
- Any credential in the repository.

## Constraints

- Python and Streamlit (Streamlit Community Cloud deployment). Connection through `st.connection("sql")` with secrets in `.streamlit/secrets.toml` locally and the Secrets panel in deployment. Never in the repo.
- Repo: `gustavopennagiesb-ncf/menu_to_movement_app` (public). Root of the repo is the app folder (`app.py` at the root).
- Time: app feature freeze Dec 7, video Dec 8, final URL Dec 11.
- The formula is fixed: `minutes = kcal / (MET x weight_kg) x 60`. The helper `minutes_needed` already has tests; keep them passing.
- Queries must filter `m.is_meal` and `calories > 0`. Year filter 2018 unless a view says otherwise (Starbucks coverage differs by year; do not compare years for that chain).
- Data available (verified): 96 restaurants, 11 categories, 35,824 meal items, 1,111 activities. Tables: `restaurant`, `food_category`, `menu_item` (with `is_meal`), `item_year`, `activity`, `etl_rejects`, `etl_step_counts`.

## Approaches considered

| Approach | Trade-off |
|---|---|
| A. Streamlit with Plotly, a theme and native components only | Lowest risk and effort. Looks good but recognizably "a Streamlit app". |
| **B. Streamlit plus selective custom HTML/CSS (chosen)** | Product-like look (big result cards, custom typography and spacing) at medium effort. Risk: injected CSS can break on Streamlit upgrades. Mitigation below. |
| C. Dash | Full layout control, but rebuilding the connection, deploy and tests costs most of the remaining time for a small visual gain. Rejected. |

Chosen by the requester: B. Mitigations: pin the Streamlit version in `requirements.txt`; keep all custom CSS and HTML in one module (`ui.py`) so it can be removed without touching the logic; use native Streamlit components for every control and for the charts, and custom HTML only for the result cards, hero header and the "equivalent" sentences.

## Design

### Structure (decisions made with the requester)

- Single page app with a header and four tabs (`st.tabs`): **Meal**, **Compare chains**, **Explore**, **Data quality**.
- Weight is a global control (sidebar or header slider), default 70 kg, used by every tab.
- Custom theme in `.streamlit/config.toml` (committed; it holds no secrets).

### Tab 1: Meal

- Selectors: restaurant, then menu item (only items with `is_meal` and calories > 0, 2018).
- Hero: item name and kcal, then four result cards for four default activities (competitive soccer, casual soccer, jogging, walking), each showing minutes and the activity name.
- Chart: horizontal bar chart of minutes for a set of activities; the user can search and add activities.
- A plain-language line, for example "That is about X% of a 90-minute soccer game".

### Tab 2: Compare chains

- Median calories of main dishes by restaurant (the existing query Q2: categories Entrees, Burgers, Sandwiches, Pizza, at least 20 items) as a bar chart, with the same result also shown in minutes for a chosen activity at the chosen weight.
- Ranking top and bottom chains.

### Tab 3: Explore

- Reverse question: pick an activity and a duration (for example 30 minutes of jogging) and list the menu items that fit that budget, with a calorie range control. This is what makes the app usable in both directions.

### Tab 4: Data quality

- Calories coverage by year (existing Q4), count of meals vs non-meals (35,824 vs 2,013), rejected rows by reason from `etl_rejects`, and the list of limitations (about 17% items with no calories, Starbucks 2017 vs 2018, gross estimate, ages 19-59, data from 2017-2018).

### Files

- `app.py`: layout and tabs.
- `ui.py`: all custom CSS/HTML helpers (result cards, hero, theme tweaks).
- `queries.py`: all SQL strings and `conn.query` calls with `ttl` (so Pedri's materialized view can replace a query without touching the UI).
- `calc.py` or kept in `app.py`: `minutes_needed` (the existing tests must keep passing).
- `.streamlit/config.toml`: theme.
- `requirements.txt`: add `plotly`, pin versions.
- `test_app.py`: keep; add tests for any new pure functions (for example the "equivalent" sentence builder).

## Parts the builder decides

- Exact colors, fonts, spacing and copy (English UI text).
- Which extra activities appear by default in the chart.
- Whether weight lives in the sidebar or the header.
- Chart library details (Plotly Express is the assumption).
- Caching `ttl` values per query.

## Decisions added after review (marked as the designer's calls)

- **Data quality tab filters (designer's call).** The `is_meal` and `calories > 0` rule applies to the Meal, Compare chains and Explore tabs only. The Data quality tab is exempt, because its purpose is to count what the other tabs exclude.
- **Coverage definition (from the existing Q4).** Coverage by year = `count(calories) / count(*)` over all `item_year` rows of that year (79.1% in 2017, 86.9% in 2018), with no `is_meal` filter. The overall "about 17% with no calories" is the same measure over all years (9,520 of 55,066 loaded rows). The SQL for Q2 and Q4 is in `03_queries.sql` and in Appendix D of the project doc.
- **Explore tab semantics (designer's call).** The user picks an activity and a time budget in minutes. An item "fits" when its cost is at most the budget: `calories <= MET x weight_kg x minutes / 60`. Results are sorted by calories descending (closest to the budget first), limited to 50 rows, with `is_meal` and `calories > 0`. There is no separate calorie range control: the budget already sets the ceiling. An optional restaurant filter narrows the list.
- **Live vs static numbers (designer's call).** Counts and percentages (coverage, meals vs non-meals, rejects by reason) come from live queries. Assumptions that are not data (gross formula, ages 19-59, years 2017-2018) are static text labelled "Assumptions".
- **UI language (designer's call, assumed from the audience).** English.
- **Equivalent sentence unit (designer's call).** A 90-minute soccer game, as a named constant that is easy to change.
- **Build order (designer's call).** Theme and `ui.py` first, then the Meal tab, then Data quality, Compare chains and Explore.
