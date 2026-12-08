# Video script: Menu to Movement

Rewritten Dec 7, 2026 for the Dash app and an AI-voiced, faceless video (the professor's brief: faceless
recordings, AI-generated voices, generated visuals). Target length about 6.5 minutes. If you need 5,
cut section 5 first, then section 6.

Every number below was checked on Dec 7 against the live app, `README.md` and the SQL in `sql/`.

**Promise.** For the professor grading IDC 5130, this video shows two public files becoming a
checked PostgreSQL database that turns any restaurant meal into minutes of exercise.

**How to read this file.** Lines starting with `>` are the narration: the AI voice reads them exactly
as written, so they spell things the way they should be spoken ("third normal form", not "3NF").
**Show** and **Do** say what is on screen. **Clip** says who records it:

- *webreel*: recorded automatically from the live site (`video/webreel.config.json`).
- *by hand*: QuickTime screen recording, because it needs the Supabase login or a code editor.
- *generated*: built in HyperFrames.

Never show the Supabase Secrets panel, the Render environment page or a connection string.

---

## 0. Title card (0:00–0:05)

**Clip:** generated. "Menu to Movement", the subtitle "What does a restaurant meal cost in exercise?",
the formula `minutes = kcal / (MET × weight in kg) × 60`, the team names and "IDC 5130 · Fall 2026".
No narration; a short music sting.

---

## 1. The question (0:05–0:45)

**Clip:** webreel `s1-question`. **Show:** the live app, Meal tab, McDonald's, Big Mac, 70 kg. Scroll
slowly from the header to the four activity cards.

> A Big Mac has 540 calories. For most people, that number means almost nothing.
>
> Menu to Movement turns it into something you can feel: minutes of exercise. At 70 kilos, one Big Mac
> costs 49 minutes of competitive soccer, 62 minutes of jogging, 66 of casual soccer, or 132 minutes of
> walking.
>
> The formula is simple: calories, divided by the activity's MET value times your weight, times 60.
> MET measures how hard an activity is, so the most intense activity, soccer, costs the fewest minutes.
>
> Every number in the app comes from a live query to a PostgreSQL database on Supabase. Nothing is
> hard-coded.
>
> In the next six minutes: how we modeled the data, how the load checks itself, and what the app derives
> from it.

---

## 2. The data and the model (0:45–1:55)

**Clip:** by hand. **Show:** `sql/04_final_schema.sql`, scrolling slowly. Pause on `menu_item`, then
`item_year`, then the CHECK constraints.

> We combined two public sources. The first is New York City's MenuStat file: 65,219 rows and 49 columns,
> covering 96 restaurant chains in 2017 and 2018. The second is the 2024 Adult Compendium of Physical
> Activities: 1,111 activities, each with its MET value.
>
> The schema is in third normal form, and one observation shaped it. Between 2017 and 2018, thousands of
> items change their name or their nutrition, but no item ever changes its restaurant or its category.
> So the facts that never change live in one table, menu item. The facts that change by year live in
> another, item year, with one row per item per year.
>
> We also found that the source's restaurant ID is not a safe key: two different chains share the IDs 28
> and 69. So restaurants are keyed by name.
>
> Constraints catch bad data at write time. Calories can be missing, but never negative. A MET value must
> be above zero and below 30.

---

## 3. The ETL (1:55–3:35) — the strongest part

### 3a. Rejects and the reconciliation check (about 45 s, core)

**Clip:** by hand. **Show:** `sql/05_etl.sql`, scrolled to the reconciliation check, then the
`etl_rejects` table grouped by reason. Run the script once before recording, so 3b is a repeat run.

> Both files are loaded untouched into staging tables. Then one script validates, cleans and loads
> everything.
>
> Nothing is dropped silently. Every row that fails a rule goes to a rejects table, with its reason. In
> our data, all 10,153 rejected rows are toppings, which are not meals. The other rules, for bad keys,
> duplicates, malformed activity codes and out-of-range MET values, found nothing in this data.
>
> Every run checks its own arithmetic: rows read must equal rows loaded plus rows rejected. 65,219 equals
> 55,066 plus 10,153. If those numbers ever stop adding up, the whole run is rolled back.

### 3b. The repeat run (about 20 s, core)

**Do:** run the script in the Supabase SQL Editor. Show the six step counts for the new run: zero
inserted, zero updated. Cut the wait while it runs.

> And the script is idempotent. This is a repeat run, so it inserts nothing and updates nothing. Loading
> twice leaves the database exactly as it was.

### 3c. What the ETL caught (about 35 s, cuttable after 5 and 6)

**Show:** `etl_step_counts`, filtered to the `is_meal` step, runs 5 to 8.

> The best proof that the ETL works is a problem it found on its own. We have a derived flag that
> separates real meals from add-ons and upgrades. When we moved that rule inside the ETL, run 5 updated
> 8 rows, and every run after it updated none.
>
> Those 8 rows showed that the database was still using an older version of our rule. They were items
> like "Add a Broiled Petite Lobster Tail" and two gallons of flavoring syrup. None of them is a meal. The
> script found the drift, corrected it, and settled.

---

## 4. Derived information (3:35–4:55)

**Clip:** webreel `s4-tabs`. **Show:** add the Big Mac to the order, then open each tab in turn.

> The app turns those tables into answers. Add a meal to your order, and the overview totals the calories,
> the minutes for each activity, the walking distance, and the nutrients we have.

**Compare chains tab:**

> Compare chains ranks restaurants by their median main dish: entrees, burgers, sandwiches and pizza, in
> 2018, for chains with at least 20 of them. The median comes straight from PostgreSQL's percentile
> function, not from Python.

**Explore tab:**

> Explore asks the reverse question. If you have 30 minutes of jogging, what can you eat? At 70 kilos, the
> ceiling is 262 calories. One query with distinct on picks the largest meal from each chain that still
> fits.

**What changed tab:**

> What changed joins the item year table to itself, so each item is compared with its own other year.
> 13,577 items have calories in both
> years. 94 of those pairs look like a change in serving size rather than a recipe, so they are listed
> openly and left out of the averages.

**Data quality tab:**

> And Data quality counts what everything else leaves out: 35,816 meals, two thousand and twenty-one non-meals, 10,153
> rejected rows, and 17.3 percent of item-years with no calorie value. That share is computed live.

---

## 5. Performance (4:55–5:35) — cut this first if short

**Clip:** by hand. **Show:** `docs/advanced_sql_results.md`, the before and after plans.

> We measured before we optimised, with explain analyze, on a local copy of the database. An index on the
> restaurant key made the item list about eight times faster. A materialized view took the top three
> meals per restaurant from 159 milliseconds to under one.
>
> And one honest finding: after we added a calorie index, the planner chose it for that query and made it
> slower. That is why we built the view.

---

## 6. Honesty about the limits (5:35–6:15)

**Clip:** webreel or by hand. **Show:** the Assumptions block at the bottom of the Data quality tab.

> A few limits we want to be clear about.
>
> This is a gross estimate. We do not subtract the energy your body burns at rest anyway. The MET values
> are for adults from 19 to 59. The menus are from 2017 and 2018.
>
> Missing calories stay missing. Counting them as zero would make those meals look free.
>
> And our meal rule is deliberately cautious. If an item is called an add-on in either year, it counts as
> an add-on in both. Restaurants often drop the label in a later year, so this catches them, at the cost
> of leaving out a few borderline items.

---

## 7. Why PostgreSQL, and close (6:15–6:40)

**Clip:** generated end card with the live URL and the team names, over the app.

> Why PostgreSQL? Our data is relational: an item belongs to one chain and one category, with one row per
> year. We needed joins, window functions, constraints that refuse bad data, and an ETL that can run
> twice safely. A document database would have made all of that our own code to write and test.
>
> That is Menu to Movement. It is live at menu dash to dash movement, dot on render, dot com.
>
> The voice in this video was generated with AI, from a script written by our team.

---

## Chapters

Use these if the video is uploaded to a platform with chapters (first one must be 00:00; fill the
other timecodes after the edit):

00:00 What a Big Mac costs in exercise · The data model · An ETL that checks itself · What the app
derives · Performance · Limits · Why PostgreSQL

## AI voice notes

- Generate section 1 with two or three voices first and pick by ear. A plain, steady reading works
  better than an expressive one.
- Listen for these words and respell them in the narration file if the voice gets them wrong:
  PostgreSQL ("post-gress Q L"), Supabase ("soo-pa-base"), MET (said "met"), idempotent
  ("eye-dem-POH-tent"), percentile, onrender.
- The voice reads the narration files exactly. Nobody can fix a misread line in the room, so listen
  to every file once before editing.

## Runtime

About 960 words of narration, roughly 6.4 minutes at 150 words a minute, plus about 15 seconds of
dead time (title card, the ETL run, holds on results). Measure the voice's real rate on section 1 and
redo this sum before cutting.

## Before recording

- [ ] Open https://menu-to-movement.onrender.com two minutes early. The free plan sleeps.
- [ ] Open the Supabase project that morning, so the free plan has not paused it.
- [ ] Run `05_etl.sql` once before recording, so the run on camera shows zeros.
- [ ] Check that the Big Mac still gives 49, 62, 66 and 132 at 70 kg.
- [ ] Close every tab that shows credentials.
