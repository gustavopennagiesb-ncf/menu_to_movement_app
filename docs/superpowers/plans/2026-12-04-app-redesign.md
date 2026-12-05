# Menu to Movement App Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the minimal Streamlit form into a four-tab, product-looking app (Meal, Compare chains, Explore, Data quality) and package the whole project for the GitHub repo.

**Architecture:** Pure logic in `calc.py`, all SQL in `queries.py` (functions take the Streamlit connection and return DataFrames), all custom HTML/CSS in `ui.py`, layout only in `app.py`. Native Streamlit components for every control and chart; custom HTML only for the hero and result cards.

**Tech Stack:** Python, Streamlit (`st.connection("sql")`), Plotly Express, pandas, SQLAlchemy, psycopg2-binary, pytest.

**Spec:** `docs/superpowers/specs/2026-12-04-app-visual-design.md`

## Global Constraints

- Formula: `minutes = kcal / (MET x weight_kg) x 60`.
- Meal, Compare chains and Explore queries filter `m.is_meal` and `calories > 0`, year 2018. The Data quality tab is exempt from both filters.
- Every number on screen comes from a live query, except the labelled "Assumptions" text (gross formula, ages 19-59, years 2017-2018).
- All queries use bound parameters (`:name`), never string interpolation, and `ttl` caching.
- Custom CSS/HTML lives only in `ui.py`; the Streamlit version is pinned in `requirements.txt`.
- UI text is in English. The equivalent unit is a 90-minute soccer game, defined once as `GAME_MINUTES = 90` in `calc.py`.
- No credentials in the repo: `.streamlit/secrets.toml`, `.env`, `.venv/` stay in `.gitignore`.
- Repo root is the app folder (`app.py` at the root). Weight slider range 40-150 kg, default 70.
- `minutes_needed` keeps passing its existing tests (560 kcal, MET 8, 70 kg gives 60).

## Review Focus

- A restaurant or item name with `&`, `'` or `<` (for example "BJ's Restaurant & Brewhouse", "Mac & Cheese") must not break SQL or the HTML cards. Tasks 2 and 3.
- Two menu items with the same name in the same restaurant must both be selectable (select by `menu_item_id`, not by label). Task 2 and Task 4.
- A restaurant with no meal items after filtering, or an activity search with no hits, shows a message instead of an error. Task 4.
- Explore with a tiny budget (for example 1 minute) returns zero rows and a message, not an error. Tasks 1 and 7.
- Weight at the slider limits (40 and 150) and a very large result (for example 3,000 kcal walking) render without overflow or exception. Tasks 1 and 3.

---

### Task 1: Pure calculations

**Files:**
- Create: `calc.py`, `tests/test_calc.py`
- Delete: `test_app.py` (its tests move here)
- Modify: `app.py` (import `minutes_needed` from `calc`)

**Interfaces:**
- Produces: `GAME_MINUTES: int = 90`; `minutes_needed(kcal: float, met: float, weight_kg: float) -> float`; `max_kcal_for_budget(met: float, weight_kg: float, minutes: float) -> float`; `game_equivalent(minutes: float) -> str`.

- [ ] **Step 1: Write failing tests in `tests/test_calc.py`:** `test_minutes_needed` (560, 8, 70 -> 60); `test_big_mac_jogging` (540, 7, 70 rounds to 66); `test_max_kcal_for_budget` (7, 70, 30 -> 245); `test_budget_roundtrip` (`minutes_needed(max_kcal_for_budget(8, 70, 45), 8, 70)` approx 45); `test_game_equivalent_percent` (`game_equivalent(45)` equals `"about 50% of a 90-minute soccer game"`); `test_game_equivalent_many` (`game_equivalent(180)` equals `"about 2.0 soccer games (90 minutes each)"`); `test_game_equivalent_zero` (0 -> `"less than 1% of a 90-minute soccer game"`).
- [ ] **Step 2:** Run `python -m pytest tests/test_calc.py -v`. Expected: FAIL (module not found).
- [ ] **Step 3:** Implement the three functions in `calc.py`. `game_equivalent`: under 1% uses the "less than 1%" text; from 1% up to but not including 200% shows a rounded integer percent; 200% and above shows games with one decimal.
- [ ] **Step 4:** Run the tests. Expected: all PASS.
- [ ] **Step 5:** Commit: `git add calc.py tests app.py && git rm test_app.py && git commit -m "feat: pure calculation module with tests"`.

### Task 2: Queries module

**Files:**
- Create: `queries.py`, `tests/test_queries.py`

**Interfaces:**
- Consumes: a `conn` object exposing `conn.query(sql: str, params: dict | None = None, ttl: int = ...) -> pandas.DataFrame`.
- Produces (all return `pandas.DataFrame`):
  - `list_restaurants(conn)` -> `restaurant_name`
  - `list_items(conn, restaurant: str)` -> `menu_item_id, item_name, calories`
  - `search_activities(conn, term: str, limit: int = 20)` -> `activity_code, activity_description, met_value`
  - `default_activities(conn)` -> same columns, for codes `15605, 15610, 12020, 17160` (competitive soccer, casual soccer, jogging, walking)
  - `chain_medians(conn)` -> `restaurant_name, items, median_kcal` (Q2 definition: categories Entrees, Burgers, Sandwiches, Pizza; at least 20 items; 2018)
  - `items_within_budget(conn, max_kcal: float, restaurant: str | None, limit: int = 50)` -> `restaurant_name, item_name, calories`, sorted by calories descending
  - `coverage_by_year(conn)` -> `year, items, with_calories, pct_with_calories` (Q4 definition, no filters)
  - `meal_split(conn)` -> `is_meal, items`
  - `rejects_by_reason(conn)` -> `source_table, reason, rows`

- [ ] **Step 1: Write failing tests with a `FakeConn`** that records `(sql, params)` and returns an empty DataFrame: `test_list_items_binds_restaurant` (params equal `{"r": "BJ's Restaurant & Brewhouse"}` and the name is not in the SQL text); `test_list_items_filters_meal_and_calories` (SQL contains `m.is_meal` and `calories > 0`); `test_list_items_returns_item_id` (SQL selects `menu_item_id`); `test_items_within_budget_optional_restaurant` (with `None` there is no restaurant predicate; with a name it is bound); `test_items_within_budget_limit_and_order` (SQL has `order by` calories desc and the limit is bound); `test_data_quality_queries_unfiltered` (SQL of `coverage_by_year`, `meal_split`, `rejects_by_reason` does not contain `is_meal =` nor `calories > 0`); `test_every_query_sets_ttl` (each call passes `ttl`).
- [ ] **Step 2:** Run `python -m pytest tests/test_queries.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the functions. Copy the SQL from `03_queries.sql` (Q2, Q4) and the app query; use a module constant `YEAR = 2018`. `search_activities` binds `%term%` with `ilike`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `git add queries.py tests/test_queries.py && git commit -m "feat: queries module with bound parameters"`.

### Task 3: UI helpers and theme

**Files:**
- Create: `ui.py`, `tests/test_ui.py`, `.streamlit/config.toml`
- Modify: `requirements.txt` (add `plotly`, pin `streamlit`, `plotly`, `pandas` to the versions from `pip freeze` at execution time)

**Interfaces:**
- Produces: `inject_css() -> None` (one `st.markdown(..., unsafe_allow_html=True)` call); `hero_html(item_name: str, kcal: float, restaurant: str) -> str`; `result_card_html(minutes: float, activity: str) -> str`; `ACCENT: str` (hex color used by Plotly charts too).

- [ ] **Step 1: Write failing tests:** `test_hero_escapes_html` (`hero_html("Mac & Cheese <b>", 600, "BJ's")` contains `Mac &amp; Cheese &lt;b&gt;` and no raw `<b>`); `test_card_shows_rounded_minutes` (`result_card_html(65.6, "Jogging")` contains `66` and `Jogging`); `test_card_large_value` (`result_card_html(3000, "Walking")` contains `3,000`); `test_card_activity_escaped`.
- [ ] **Step 2:** Run `python -m pytest tests/test_ui.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement with `html.escape` on all user-supplied text; minutes formatted with a thousands separator. Add the theme (one accent color, font, light base) in `.streamlit/config.toml`; it holds no secrets.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `git add ui.py tests/test_ui.py .streamlit/config.toml requirements.txt && git commit -m "feat: ui helpers and theme"`.

### Task 4: App shell and Meal tab

**Files:**
- Modify: `app.py` (layout only; no SQL strings, no formulas)

**Interfaces:**
- Consumes: Task 1, 2 and 3 interfaces.
- Produces: `main() -> None`, called under `if __name__ == "__main__"`; a global weight slider (40-150, default 70) returned as `weight_kg`; four tabs in this order: Meal, Compare chains, Explore, Data quality. Tabs 2-4 call `render_compare(conn, weight_kg)`, `render_explore(conn, weight_kg)` and `render_quality(conn)` (defined as stubs showing "Coming soon" until Tasks 5-7).

- [ ] **Step 1:** Implement the Meal tab: restaurant select, then item select keyed by `menu_item_id` (the label may repeat), hero, four result cards from `default_activities`, a Plotly horizontal bar chart of minutes for those plus any activities added through `search_activities`, and the `game_equivalent` sentence for jogging.
- [ ] **Step 2:** Empty states: no items for a restaurant shows `st.warning` and stops that tab only; no activity hits shows `st.info`.
- [ ] **Step 3:** Footer caption with the Assumptions text (gross formula, ages 19-59, 2017-2018 data).
- [ ] **Step 4: Verify (needs the local `secrets.toml`; run by Gustavo):** `streamlit run app.py`. Expected: McDonald's, Big Mac, 70 kg shows 49, 62, 66 and 132 minutes on the four cards; BJ's list has no "Add On" items; changing the weight updates all cards.
- [ ] **Step 5:** Commit: `git add app.py && git commit -m "feat: app shell and Meal tab"`.

### Task 5: Data quality tab

**Files:**
- Modify: `app.py` (`render_quality`)

**Interfaces:**
- Consumes: `coverage_by_year`, `meal_split`, `rejects_by_reason`.

- [ ] **Step 1:** Implement `render_quality(conn)`: coverage by year bar chart, a meals vs non-meals metric pair (35,824 and 2,013 expected today, read live), a table of rejects by reason, and the "Assumptions" static text block.
- [ ] **Step 2: Verify:** the tab shows 79.1% for 2017 and 86.9% for 2018, and rejects total 10,153.
- [ ] **Step 3:** Commit: `git commit -am "feat: data quality tab"`.

### Task 6: Compare chains tab

**Files:**
- Modify: `app.py` (`render_compare`)

**Interfaces:**
- Consumes: `chain_medians`, `search_activities`, `minutes_needed`.

- [ ] **Step 1:** Implement `render_compare(conn, weight_kg)`: an activity select (default jogging), a bar chart of median calories by chain, a second metric of minutes for the chosen activity, and top 5 and bottom 5 lists.
- [ ] **Step 2: Verify:** the top of the list is Hooters (1220 kcal), O'Charley's (1035), Zaxby's (1000), as in Q2.
- [ ] **Step 3:** Commit: `git commit -am "feat: compare chains tab"`.

### Task 7: Explore tab

**Files:**
- Modify: `app.py` (`render_explore`)

**Interfaces:**
- Consumes: `items_within_budget`, `max_kcal_for_budget`, `search_activities`.

- [ ] **Step 1:** Implement `render_explore(conn, weight_kg)`: activity search and select, a minutes budget slider (5-180, default 30), an optional restaurant select ("All"), then the table from `items_within_budget` with a minutes column.
- [ ] **Step 2:** Empty state: a budget under the smallest item shows `st.info("No menu item fits this budget.")`.
- [ ] **Step 3: Verify:** jogging, 30 minutes, 70 kg yields a ceiling of 245 kcal; every listed item has at most 245 kcal; a 1-minute budget shows the empty message.
- [ ] **Step 4:** Commit: `git commit -am "feat: explore tab"`.

### Task 8: Package the whole project for GitHub

**Files:**
- Create: `README.md` (three sections: What did you build, How does the data become useful information, Why did you make the key choices, plus Limitations), `docs/PROJECT_CONTEXT.md` (the team context and task split), `sql/` (`03_queries.sql`, `04_final_schema.sql`, `05_etl.sql`, `06_is_meal.sql`), `data/README.md` (explains where the two CSVs go and their sources)
- Modify: `.gitignore` (keep `.DS_Store`, `.env`, `.venv/`, `.streamlit/secrets.toml`)

- [ ] **Step 1:** Copy the SQL from the project doc appendices B, C and D and the `refresh_is_meal` script into `sql/`, with the `is_meal` column added to `04_final_schema.sql` and the `is_meal` step added to `05_etl.sql`. Comments in English.
- [ ] **Step 2:** Write `README.md` and `docs/PROJECT_CONTEXT.md`; the README run instructions never contain a password.
- [ ] **Step 3: Verify:** `git status` lists no `secrets.toml`, `.env` or `.venv`; `python -m pytest -q` passes.
- [ ] **Step 4:** Zip the folder and hand over the push commands (`git add .`, `git commit`, `git push`). The two CSVs are copied into `data/` by Gustavo; they exist only on his computer.
