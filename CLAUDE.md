# Menu to Movement: context for Claude (and for teammates)

Use this file as project context. In Claude Code it is read automatically from the repo root. In Claude on the web or phone, upload it to a Claude Project, or paste it at the start of a chat, then say which task you are working on.

## What this project is

Final project for IDC 5130, Databases for Data Science (New College of Florida, Fall 2026). The app answers: **how many minutes of exercise does a restaurant meal cost?**

    minutes = kcal / (MET x weight_kg) x 60

Stack: PostgreSQL on Supabase (free plan, session pooler, port 5432) and a Streamlit app, deployed on Streamlit Community Cloud. Repo: https://github.com/gustavopennagiesb-ncf/menu_to_movement_app

Data: NYC DOHMH MenuStat historical CSV (65,219 rows, 49 columns, 2017-2018, 96 chains) and the 2024 Adult Compendium of Physical Activities (1,111 activities with MET values).

Grading (one team grade): database design and querying 30%, ETL 25%, derived information and accuracy 20%, app 15%, database selection 5% (graded individually, already submitted), written explanation 5%. The professor reads the final URL and the README. Deadlines: video Dec 8, final URL and write-up Dec 11.

**Before starting any task, read `docs/STATUS.md`** (what is done, in progress and not started, with owners) and add your name to the task you pick. Update it in the same pull request as your work.

## Hard rules (always follow, no exceptions)

1. **Never ask for, accept, print or store a database password or full connection string.** If a user pastes one, tell them to rotate it and do not repeat it. Credentials live only in `.streamlit/secrets.toml` (local) or the Streamlit Cloud Secrets panel. Never put them in code, commits, issues, docs or chat.
2. Never commit `.streamlit/secrets.toml`, `.env` or `.venv/`. Before every commit run `git status` and read the list.
3. Do not change the formula, the database schema or the ETL without telling the team first (they are verified and graded).
4. Every number shown in the app must come from a live query. Static text is allowed only for labelled assumptions.
5. Tests must pass before any push: `python -m pytest -q` (no database needed).
6. Text submitted to the professor is in English, simple but not too informal. Use "we" for team work. SQL comments and column aliases are in English only.
7. When you write code, give the full file or function plus at least one example test, not fragments.

## Architecture (where things live)

| File | Responsibility |
|---|---|
| `app.py` | Layout and tabs only: Meal, Compare chains, Explore, Data quality. No SQL, no formulas. |
| `calc.py` | Pure formulas: `minutes_needed`, `max_kcal_for_budget`, `game_equivalent`. Fully unit tested. |
| `queries.py` | All SQL. Each function takes the connection and returns a DataFrame. User text is always a bound parameter (`:name`), every call sets `ttl`. |
| `ui.py` | All presentation: how minutes are written (`minutes_text`), the meal hero, the result cards and the bar chart. No custom HTML or CSS: everything is a native Streamlit element themed from `.streamlit/config.toml`, so Streamlit escapes user text and the charts follow the theme. |
| `tests/` | pytest. `tests/fakes.py` has fake connections so the whole app is tested without a database. |
| `sql/` | Scripts for Supabase. Run order: `04_final_schema.sql`, `05_etl.sql` (run twice), `06_is_meal.sql`, `03_queries.sql`, `07_advanced_queries.sql`. See `sql/README.md`. |
| `data/` | The source CSVs and the Compendium PDF. |
| `docs/` | `PROJECT_CONTEXT.md` (team plan and task owners), `superpowers/specs` (app design), `superpowers/plans` (implementation plan). |

## Database model (3NF)

- `restaurant(restaurant_id, restaurant_name unique)`: keyed by name because the source `Restaurant_ID` is shared by two chains (28 and 69).
- `food_category(food_category_id, category_name unique)`: 11 categories.
- `menu_item(menu_item_id, restaurant_id, food_category_id, is_meal)`: facts that never change for an item.
- `item_year(menu_item_id, year, item_name, item_description, calories, protein, ...)`: facts that change by year. Primary key `(menu_item_id, year)`. `calories` can be NULL (about 17% of rows) and NULL is never treated as zero.
- `activity(activity_code text, major_heading, met_value, activity_description)`: MET between 0 and 30.
- `etl_rejects`, `etl_step_counts`: audit tables. Reconciliation: 65,219 read = 55,066 loaded + 10,153 rejected.

Verified numbers: 96 restaurants, 37,837 menu items (35,816 meals and 2,021 non-meals), 55,066 item-years, 1,111 activities. Check: Big Mac (McDonald's, 2018) at 70 kg is 49 min of competitive soccer, 62 jogging, 66 casual soccer, 132 walking.

Query rules for meal views: year 2018, `calories > 0`, `m.is_meal`. The Data quality tab is the exception (no filters, it counts what the others exclude). Do not compare years for Starbucks (3,849 items in 2017 vs 655 in 2018). Protein values can be impossible: derived queries keep `protein * 4 <= calories`.

`is_meal` is false when any yearly name matches `add-on`, a leading `Add `, `substitut` or `upgrade`, or when the highest known calorie value is under 30 kcal.

## Known limitations (keep them visible in the app and the write-up)

Gross estimate (resting energy not subtracted); Compendium covers ages 19-59; data is 2017-2018; about 17% of items have no calories; the Compendium PDF lists 1,114 activities and 1,111 were parsed; Supabase free plan pauses after a week idle and has no backups; Row Level Security is currently unrestricted (tighten before the final submission).

## How to contribute

1. Pull first: `git pull`. Make a branch named after you and the task: `git checkout -b bruno/compare-tab-polish`.
2. Ask Claude to help with one task at a time, and tell it which file you own (see the table below). Keep changes inside your area.
3. Write or update a test first when you add logic (`calc.py`, `queries.py`, `ui.py` have tests; see `tests/test_queries.py` for the pattern with a recording connection).
4. Run `python -m pytest -q`, then `git status`, then commit with a clear message and push the branch.
5. Open a pull request on GitHub. A teammate reviews it before it is merged to `main`. Say in the PR what you changed and how you checked it.
6. Anything that needs the real database (SQL changes, new queries) must be run in the Supabase SQL Editor by the owner and the result pasted in the PR.
7. Blockers go to the team chat the same day.

## Who owns what (from `docs/PROJECT_CONTEXT.md`; check it for dates)

| Owner | Slice | Main files |
|---|---|---|
| Gustavo | Data model and ETL | `sql/04_final_schema.sql`, `sql/05_etl.sql`, `sql/06_is_meal.sql` |
| Pedri | Advanced SQL and performance (LATERAL, materialized view, indexes, `EXPLAIN (ANALYZE, BUFFERS)` before and after, more queries) | new `sql/07_advanced_queries.sql`, then `queries.py` |
| Bruno | The Streamlit app, visual polish, deployment on Streamlit Community Cloud | `app.py`, `ui.py`, `.streamlit/config.toml` |
| Juan Maya | Accuracy checks of the formula and units, README write-up, video script and recording | `README.md`, `docs/` |

Team size: the course guide allows teams of up to three and we are four; Gustavo is confirming with the professor. If the answer is three, writing and video merge into the other slices.

## How Claude should behave here

- Start by reading `docs/PROJECT_CONTEXT.md` and the file you are asked to change. Do not invent tables, columns or numbers: check `sql/` and this file.
- Prefer small changes with tests. Explain what you changed in plain language, with simple but not too informal English for anything that goes to the professor.
- If something requires the real database, say so and give the SQL for the owner to run in the Supabase SQL Editor instead of guessing the result.
- When something looks wrong in the data (duplicates, NULLs, impossible values), flag it and propose a rule; do not silently drop rows.
