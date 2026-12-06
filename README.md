<!-- DRAFT: the team must review this write-up (especially "Alternatives considered") before the Dec 11 submission. -->
# Menu to Movement: What Does a Meal Cost in Exercise?

Final project for IDC 5130, Databases for Data Science (New College of Florida, Fall 2026).

**App:** _add the Streamlit Community Cloud URL here after deploying._
**Team:** Gustavo Penna Giesbrecht and teammates (team size to be confirmed with the professor).

## 1. What did you build?

Menu to Movement answers one question: **how many minutes of exercise does a restaurant meal cost?**
A person picks a restaurant and a menu item, enters their weight, and the app shows how long they would
have to jog, play soccer, walk, or do any activity from a catalog of 1,111 to burn it off:

    minutes = kcal / (MET x weight in kg) x 60

The app has four tabs: **Meal** (result cards and a chart for one item), **Compare chains** (median main dish by
restaurant, in minutes), **Explore** (the reverse question: which meals fit in 30 minutes of jogging?), and
**Data quality** (what the data covers and what was left out). Every number comes from a live query to a PostgreSQL
database on Supabase.

Example (Big Mac, McDonald's, 2018, 70 kg): 49 min of competitive soccer, 62 min of jogging, 66 min of casual soccer, 132 min of walking.

## 2. How does the data become useful information?

| Step | What happens |
|---|---|
| Sources | NYC DOHMH MenuStat historical file (65,219 rows, 49 columns, 2017-2018, 96 chains) and the 2024 Adult Compendium of Physical Activities (1,111 activities with MET values, parsed from the PDF). |
| Load | Both CSVs are imported unchanged into staging tables (`stg_menustat`, `stg_compendium`). |
| Transform (ETL) | One idempotent SQL script (`sql/05_etl.sql`) validates, cleans and loads the final tables. Rows that fail a rule are kept in `etl_rejects` with a reason (`BAD_KEY`, `NON_MEAL_TOPPING`, `DUPLICATE_KEY`, `BAD_CODE`, `MET_OUT_OF_RANGE`). Every run checks that rows read = rows loaded + rows rejected (65,219 = 55,066 + 10,153) and aborts otherwise. Counts per step are stored in `etl_step_counts`. A second run inserts and updates 0 rows. |
| Model (3NF) | `restaurant`, `food_category`, `menu_item` (facts that never change for an item), `item_year` (facts that change by year, such as name and nutrition), and `activity`. Keys, foreign keys and CHECK constraints enforce integrity. |
| Derived information | Minutes of exercise per item and activity (the formula above); median calories by chain; items that fit a time budget; calorie coverage by year; a derived `is_meal` flag (`sql/06_is_meal.sql`) that separates real meals from add-ons, substitutions, upgrades and near-zero-calorie drinks. |
| App | Streamlit reads the database live through `st.connection("sql")`, with cached, parameterized queries (`queries.py`), pure calculations (`calc.py`) and all custom HTML/CSS in one file (`ui.py`). |

## 3. Why did you make the key choices?

- **PostgreSQL on Supabase.** The data is relational (restaurants, items, years, activities) and needs joins,
  window functions, constraints and an idempotent ETL, which PostgreSQL does well; Supabase provides a hosted free
  instance with a session pooler for the app.
- **Items versus item-years.** Names and nutrition change between years for thousands of items, so they live in
  `item_year`; restaurant and category never change for an item, so they live in `menu_item` (third normal form).
- **Restaurants keyed by name.** `Restaurant_ID` is shared by two chains in the source (IDs 28 and 69), so it is not a safe key.
- **Rejects are kept, not dropped.** `etl_rejects` makes every exclusion auditable.
- **NULL calories stay NULL.** About 17% of loaded items have no calorie value. Treating them as zero would make the
  meals look free in exercise, so the app hides them and says so.
- **`is_meal` by name pattern and calorie floor.** The name in any year counts, because restaurants often drop the
  "Add On" label in a later year. The cost is a few borderline items classified conservatively.
- **Streamlit with custom HTML only for the result cards.** It keeps the app in Python and deployable from this repo,
  while the cards give a product-like look. All custom CSS is isolated in `ui.py`.

### Limitations and alternatives

- The formula is a gross estimate (resting energy is not subtracted) and the Compendium covers ages 19-59.
- The menu data is from 2017-2018. Starbucks has 3,849 items in 2017 and 655 in 2018, so years are not compared for that chain.
- About 17% of items have no calorie value; 2,021 of 37,837 items (5.3%) are excluded as non-meals.
- Some source values are impossible (for example protein above what the calories allow); derived queries filter them.
- The Compendium PDF lists 1,114 activities and 1,111 were parsed.
- Alternatives considered: a document database (rejected: the data is relational and needs constraints and joins),
  a BI tool (rejected: less control over live parameterized queries), and Dash instead of Streamlit (rejected: more code
  for a small visual gain).

## Run it locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                      # unit and app tests (no database needed)
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# edit .streamlit/secrets.toml with your Supabase session-pooler values (never commit it)
streamlit run app.py
```

Never commit credentials. `.streamlit/secrets.toml`, `.env` and `.venv/` are in `.gitignore`;
on Streamlit Community Cloud the same values go in the app's **Secrets** panel.

## Repository layout

```
app.py          layout and tabs
calc.py         pure formulas (tested)
queries.py      all SQL, parameterized (tested)
ui.py           custom HTML/CSS for the result cards
tests/          pytest tests, including app tests with a fake database
sql/            schema, ETL, queries and is_meal scripts
data/           source CSVs and Compendium PDF
docs/           team context, design and implementation plan
CLAUDE.md       project context for Claude (and teammates): rules, architecture, how to contribute
```
