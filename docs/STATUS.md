# Project status (read this before starting any task)

Last updated: Dec 6, 2026, 7:15 PM (ET). Update this file in the same pull request as your work, so nobody repeats it.

## 2026-12-06: a Dash version of the app, and the tray (branch `dash-port`, not merged)

- **Live (2026-12-06):** https://menu-to-movement.onrender.com, on Render's free plan, built
  from branch `dash-port` through `render.yaml` (steps in `docs/DEPLOY_DASH.md`). Checked
  against the real database: the Meal tab opens on the Big Mac, 49 / 62 / 66 / 132 minutes at
  70 kg. The free service sleeps when idle: open it a minute before recording or grading.
  The Streamlit app is still at https://menutomovementapp.streamlit.app (branch `main`).

- `app_dash.py` (layout and wiring), `dash_views.py` (what each tab shows), `dash_data.py`
  (connection: `DB_*` environment variables or the local secrets file), `assets/style.css`.
  Same queries, `calc.py` and `shared.py` as the Streamlit app. Run with `python app_dash.py`,
  or `gunicorn app_dash:server` when hosted. **Open decisions:** which URL is the final one,
  and the team's approval of how credentials are set. The host reads `DB_HOST`, `DB_PORT`,
  `DB_USER`, `DB_PASSWORD` and `DB_NAME` as five separate values, which changes the credential
  location in CLAUDE.md rule 1.
- **Design critique pass (Impeccable, 2026-12-06), measured on the live page at 1280 and 390 px:**
  tabs wrap on phones so all five are visible; touch targets at least 44 px on small screens;
  secondary text contrast raised from 4.4:1 to 5.4:1 (WCAG AA); labels at least 13 px; charts reserve
  their height so the page does not jump when they load; the hero leads with the item name; the
  Explore time budget shows its value instead of a tooltip over its label; one section adds
  activities to the chart; the header formula explains MET on hover. The automatic detector could
  not run (no Chrome on this machine), so those checks were done by hand in the browser.
- **The tray** (Meal tab, Dash only): "Add to my order" builds a whole order, kept in the
  browser session. It shows total kcal, minutes for the four default activities, walking
  distance (5 km/h, labelled, independent of the MET), and what is in the order: sodium, sugar,
  protein, total fat, fibre, with the share of an adult daily value (FDA) where one applies.
  A missing nutrient, or a protein value that is impossible for its calories, is not
  counted and the page says how many items it left out. A picker over the 22 Compendium
  groups adds any of the 1,111 activities to the chart and to the order.
  Checked in the browser against the real database: two Big Macs are 1,080 kcal, 97 / 123 /
  132 / 264 minutes at 70 kg; one Big Mac is still 49 / 62 / 66 / 132.
- 154 tests pass without a database. New SQL is three small read-only queries in `queries.py`
  (`tray_items`, `list_activity_groups`, `activities_in_group`, `activity_by_code`); no
  schema, ETL or graded query changed.
- **"What changed" tab** (Dash only): did the same dish get bigger between 2017 and 2018?
  13,577 items have calories in both years (Starbucks left out): 8,553 unchanged, 2,494 up,
  2,530 down, 2,105 moved by 50 kcal or more. The naive comparison is dominated by serving-size
  changes (a whole pizza that became a slice, a slice that became a whole cake), so a pair
  whose larger value is at least 3x the smaller is treated as a probable serving-size change:
  94 pairs, listed openly on the page. The chart is the average change per chain (chains with
  at least 20 comparable items); a table lists the largest changes that survive the rule.
  The four judgement calls (3x, 50 kcal, 20 items, Starbucks) are constants in `queries.py`
  and are written on the page. Four read-only queries (`change_summary`, `chain_changes`,
  `biggest_moves`, `size_changes`), checked on the real database and tested on SQLite.
  167 tests pass without a database.

## 2026-12-07: own foods, and a bolder look (Dash app, branch `dash-port`)

- **Own foods (Meal tab):** "Ate something that is not on the menu?" lets the reader type a food from its label (name, calories, and optional sodium, fat, fiber, protein). It joins the order like a menu item and counts in minutes and nutrients. A blank nutrient is not counted as zero. It lives only in the browser session (`custom-foods` store, negative ids); **nothing is written to the database.**
- **Sharing an own food (built, waiting for the owner to run the SQL):** a tick box sends the typed food for review into a new table `user_food` (`sql/08_user_food.sql`: separate from `menu_item`, CHECK limits, unique per name+calories, RLS on with no policy). It starts `pending` and is shown to nobody until the owner approves it with one `update`. The app lists only `approved` rows ("Foods shared by others") and refuses more than 30 submissions an hour in total. The app cannot approve its own rows. **Not yet run on Supabase and not tested against real PostgreSQL** (there is none locally): run `08`, then approve a test row and check the picker. The team must hear about this before the final submission (CLAUDE.md rule 3); the app still uses the existing database role, and the optional read-mostly role is described at the end of `08`.
- **README rewritten for the Dash version (Dec 7):** tabs, tray, What changed, own foods, related work, limitations, run instructions, layout; ETL and database sections kept. Still to do by hand: confirm team size, final URL after `dash-port` is merged.
- **The order, reorganised (Dec 7):** a dark "Whole order" overview (items, kcal, jogging minutes for all of it, the four activity cards, walking distance, nutrients of the whole order), then "Meal by meal": one panel per meal with its kcal, share of the order, minutes for the four default activities, its own nutrients (n/a when missing) and a Remove button. 199 tests.
- **Shorter Meal tab (Dec 7):** controls in one bar; own food and activity picker folded into two boxes; the selected item shows above the order; the order is one dark overview (total, four activities, walking distance) plus five nutrient cards plus compact meal panels. The page with a three-item order went from 2,893 px to about 2,235 px. 199 tests.
- **Look:** dark header, weight bar on top, big-number result panel in the Meal tab.
- Tests: 193 pass.

## 2026-12-06: visual redesign of the app (Bruno's slice)

The app worked but looked unfinished: a saturated orange in blocks, hand-painted
cards that matched nothing else on the page, and Plotly charts in Streamlit's own
blue, because a chart never saw our CSS.

What changed:

- `.streamlit/config.toml` is now the whole design. A deeper orange (`#C2410C`),
  warm neutral surfaces, Inter with the system sans as a fallback, heading sizes,
  radius, border colour, and the categorical chart colours, so a chart comes out
  in the app's colour without anyone passing a colour to it.
- `ui.py` has no HTML or CSS left. The hero is `st.container(border=True)` with a
  caption, a subheading and a `st.badge`; each result card is `st.metric(border=True)`.
  The one rule that is ours, that a real cost never reads as "0", is now the pure
  function `ui.minutes_text` and is still tested on its own.
- The three Plotly charts are gone, and with them the `plotly` dependency. Bars are
  drawn with Altair through `ui.bars`, with each value written at the end of its bar.
  We did not use `st.bar_chart`: the built-in charts pan and zoom when the reader
  scrolls over them, so one scroll during the video would rewrite the axis.
- 81 tests pass without a database. The app tests now read the cards from
  `st.metric` instead of parsing our own HTML out of the page.

Not done here: the look was checked against the fake-data app and the live app, not
against a local database, because the local `.streamlit/secrets.toml` still holds the
whole connection URI in its `password` field and the app refuses it (correctly, with
the message we added for exactly that mistake).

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

- **The app is live and verified: https://menutomovementapp.streamlit.app** Checked against the
  live database: McDonald's Big Mac at 70 kg gives 49 competitive soccer, 62 jogging, 66 casual
  soccer and 132 walking, each under the right activity, which is the check in `CLAUDE.md`. The
  Data quality tab reads 35,816 meals, 2,021 non-meals, 10,153 rejected rows and 17.3% without a
  calorie value, all matching the verified counts, and the new usable-share chart gives 76.8%
  for 2017 and 83.4% for 2018 against the real data.
- The deploy failed five times over, and each failure hid the next one, which is worth writing
  down because the first message we wrote sent us to the wrong place twice.
  1. The Secrets panel was empty. The app said only "The app cannot reach its database", so we
     added a message naming what to paste (fixed Dec 6, commit cc143f5).
  2. With the Secrets filled in, the page loaded for ever. psycopg2 sets no connect timeout, so
     an unreachable host is a wait, not an error, and the reader never reaches any message. The
     engine now has `connect_timeout` and `pool_pre_ping`, and every connection gets a 20 second
     `statement_timeout`, because a pooler can accept the socket and then never answer.
  3. psycopg2 was not installed on the server. Every other
     package installed, so `requirements.txt` was being read; psycopg2-binary has no wheel for
     the newest Python releases, so pip tried to build it from source, needed `pg_config` and
     failed, while the app still started. We now also require psycopg 3, which has wheels, and
     `app.available_driver()` uses whichever one is importable. Nothing in the Secrets changed.
  4. Then the pooler host was from the wrong region, and then had the wrong prefix: it is
     `aws-1`, not `aws-0`. A pooler host of another region accepts the connection and never
     answers, which is indistinguishable from a paused project.
  5. **The real one, which survived everything above:** the `password` setting held the whole
     connection string. Supabase shows `postgresql://user:password@host:5432/postgres`, and all
     109 characters of it went into `password` instead of the part between the colon and the
     `@`. The settings look complete, the server answers, and the refusal reads exactly like a
     wrong password, so it outlived a password reset, the host fix and several reboots.

  Along the way our own retries tripped the pooler's circuit breaker: with wrong credentials the
  app tried once per tab, per query and per reload, and the server then refuses new connections
  for a few minutes even with correct ones, which makes the next attempt look like a new
  problem. The first refusal now stops the rest of the run.

  **What the app learned from it.** It used to show only the exception class, which is right in
  general (a driver error carries the host and the user) but turned one-line fixes into hours of
  guessing. It now tells seven failures apart and names each: a missing driver (with the
  module), empty settings, an unreachable host, a cancelled query, refused credentials, a
  blocked pooler, and a connection string in the password field. It also reports the driver and
  the *lengths* of the username and password it read, which is what finally settled this one.
  Values never reach the page: `safe_error_text` strips hosts, users and connection strings, and
  `test_paused_database_never_shows_the_host_or_the_user` caught two real leaks while this was
  written, one of them live.
- An independent read-only audit of `queries.py` and all of `sql/` found a real drift: the five
  graded queries in `03_queries.sql` did not apply `m.is_meal`, while `queries.py` does, so the
  scripts the professor reads and the app answered the same question differently. Q2 reported
  Joe's Crab Shack at 94 items and a 790 kcal median where the Compare chains tab reports 92 and
  840, and Q3's "most protein per 100 kcal" ranked Famous Dave's "Brisket Burger Add-On" first in
  Burgers. Filtering the `Toppings & Ingredients` category instead was dead code: the ETL rejects
  that whole category, so no row of it ever reaches `food_category`. Q1, Q2, Q3 and Q5 now carry
  the documented meal filters, Q5 compares `calories > 0` rather than `is not null` and leaves
  Starbucks out, and Q4 keeps no filters because it is the data quality query.
- `07_advanced_queries.sql` could not be run where it is meant to be run. `refresh materialized
  view concurrently` is rejected inside a transaction, a function or a multi-command string, and
  the Supabase SQL Editor submits the whole buffer as one transaction, so the script would have
  aborted and rolled back the indexes and the view, printing none of the "after" plans. The script
  now uses the plain, transaction-safe form and keeps `CONCURRENTLY` as a separate statement for
  refreshing after an ETL run. The view is also dropped and recreated instead of
  `create ... if not exists`, which silently kept an old definition on re-run. L2 picks its four
  activities in a CTE: a `where` on the outer table of a `cross join lateral` is applied after the
  join, so the McDonald's scan ran 1,111 times and 1,107 results were thrown away.
- The Data quality tab counted 0 kcal rows as having a calorie value. `count(calories)` counts
  non-NULL, and 1,576 item-years record exactly 0 kcal, which every other tab excludes with
  `calories > 0`. The chart showed 86.9% for 2018 where the usable share is 83.4%. The tab now
  plots the usable share, says so, and reports the 0 kcal rows, which nothing counted before.
  The headline "No calorie value" metric was and is the NULL share.
- App polish: two items with the same name and the same calories were indistinguishable in the
  Menu item selector and now carry their id (only when the label repeats); the tables show
  "Chain", "Item", "Calories" instead of `restaurant_name`, `item_name`, `calories`; the Data
  quality tab names the Starbucks limitation and explains that nothing else depends on it.
  67 tests pass.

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

## Deferred minor items from the code review

Both are done (Dec 6): same-name items carry their id when the label repeats, and the Data
quality tab names the Starbucks limitation.

## Open, from the SQL audit (not done, each needs a decision about the ETL)

The audit also found five things in `05_etl.sql` that are correct on today's data and would be
hard failures on other data. They are not fixed, because `05_etl.sql` is verified and graded and
rule 3 says the ETL does not change without telling the team.

- `etl_rejects` has primary key `(source_table, source_key)` and no `on conflict`, and
  `source_key` is `Menu_Item_ID || '-' || Year`. Two rejected rows sharing an id and a year would
  abort the whole run. Today there are no duplicate `(Menu_Item_ID, Year)` groups.
- If `Menu_Item_ID` or `Year` were NULL, that concatenation is NULL and the insert into
  `etl_rejects.source_key not null` would abort on exactly the row it exists to record. The
  compendium branch already guards this with `coalesce(..., '(null)')`.
- The `row_number()` that marks duplicates is computed over all staging rows, including ones an
  earlier `case` arm already rejected, so a group holding one `BAD_KEY` row plus one good row
  would drop the good row. Today there are no `BAD_KEY` rows.
- The compendium `else 'MET_OUT_OF_RANGE'` arm also catches rows rejected for a blank description
  or heading, which would be reported to the Data quality tab under the wrong reason.
- The activity insert has no `distinct on`, unlike `menu_item`, so two staging rows with the same
  `activity_code` would raise "cannot affect row a second time".

One reporting point, also not changed: `rows_in` means valid rows for the `item_year` step and all
rows for the `activity` step, so `rows_in = inserted + updated + unchanged + rejected` holds for
every step except `item_year`. The 65,219 = 55,066 + 10,153 reconciliation inside the script is
correct; it is the audit table that is inconsistent with itself.
