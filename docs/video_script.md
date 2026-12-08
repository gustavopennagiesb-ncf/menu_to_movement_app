# Video script: Menu to Movement

Written Dec 6, 2026, updated Dec 7 for the Dash app. Target length **7 minutes**, built so it can be cut to 5 by dropping
sections 5 and 6. **Check the course guide for the required length and format before recording**
— nothing in our notes records it.

Record with the deployed app open in one browser tab and the Supabase SQL Editor in another.
Have `sql/05_etl.sql` and `app.py` open in the editor. Say the numbers out loud; they are the
point of the project.

---

## 1. The question (0:00–0:40)

**Show:** the deployed app, Meal tab, McDonald's and Big Mac already chosen, weight at 70 kg.

> A Big Mac is 540 calories. That number means almost nothing to most people.
>
> This is Menu to Movement. It answers one question: how many minutes of exercise does a
> restaurant meal cost? For a Big Mac at 70 kilos, that is 49 minutes of competitive soccer,
> 62 of jogging, 66 of casual soccer, or 132 minutes of walking.
>
> Every number on this screen comes from a live query against a PostgreSQL database on Supabase.
> Nothing here is hard-coded.

**Do:** drag the weight slider. Let the cards change on camera. Scroll to "The same meal in other
activities": the four cards are sorted shortest first, and each shows its intensity (Vigorous,
Moderate) and its MET value.

> Soccer at the top costs the fewest minutes because it burns the most per minute. The tag on
> each card says how hard that activity is, and the MET guide at the bottom explains the scale.

---

## 2. The data and the model (0:40–2:00)

**Show:** `sql/04_final_schema.sql`, scrolling slowly.

> Two sources. The New York City health department's MenuStat file: 65,219 rows, 49 columns,
> two years, 96 restaurant chains. And the 2024 Adult Compendium of Physical Activities, which
> gives us 1,111 activities with their MET values, the energy cost of each activity.
>
> The model is in third normal form, and one decision shaped it. Thousands of items change their
> name and their nutrition between 2017 and 2018, but no item changes its restaurant or its
> category. So facts that never change live in `menu_item`, and facts that change by year live in
> `item_year`, keyed by item and year.
>
> One more decision. The source gives every restaurant an ID, but two different chains share
> IDs 28 and 69. So we key restaurants by name instead, and we can prove why.

**Say while pointing at the CHECK constraints:** calories can be null and must never be zero;
MET values are constrained between 0 and 30.

---

## 3. The ETL (2:00–3:45) — the strongest part

**Show:** `sql/05_etl.sql`, then run it in the SQL Editor on camera.

> The ETL loads both CSVs into staging tables untouched, then validates, rejects and loads in one
> idempotent script.
>
> Nothing is silently dropped. Every rejected row is kept in `etl_rejects` with a reason: a bad
> key, a toppings category, a duplicate, a malformed activity code, a MET value out of range.
>
> Every run checks itself: rows read must equal rows loaded plus rows rejected. 65,219 equals
> 55,066 plus 10,153. If that check fails, the whole run is rolled back.

**Do:** run `05_etl.sql` live. Show the six step counts, all zeros in inserted and updated.

> This is the second run, and it inserts nothing and updates nothing. That is what idempotent
> means here: loading twice leaves the database exactly as it was.

**Show:** the `etl_step_counts` history, filtered to the `is_meal` step.

> And here is what that bought us. We have a derived flag, `is_meal`, that separates real meals
> from add-ons, substitutions and upgrades. When we moved it inside the ETL so it is recomputed on
> every run, run 5 updated 8 rows and every run after it updated none.
>
> Those 8 rows told us the database was out of step with our own rule. The flag had been set by an
> earlier manual run, before we added the clause that catches names starting with "Add". The eight
> items are things like "Add a Broiled Petite Lobster Tail" and two gallons of flavoring syrup.
> None of them is a meal.
>
> We did not find that by reading the code. The ETL found it, and the step counts say exactly when.

---

## 4. Derived information (3:45–5:00)

**Show:** the app. Click Add to my order on the Big Mac, then add a second item from another chain.

> The formula is simple: minutes equal calories divided by MET times weight in kilos, times 60.
> What makes it useful is the data behind it. Add two meals and the order overview totals them:
> calories, minutes for the four activities, walking distance, and the nutrients we have.

**Compare chains tab:**

> Median main dish by chain, in minutes of exercise. Main dishes only, chains with at least 20
> items, 2018 only.

**Explore tab:**

> And the reverse question. If I have 30 minutes to jog, what can I eat? The app computes the
> calorie ceiling and lists the meals that fit, closest to the budget first.

**What changed tab (10 seconds):**

> 13,577 menu items have a calorie value in both years. Our rule flags 94 of those pairs as probable
> serving-size changes, lists them openly, and leaves them out of the averages, so a reader does not
> compare a meal with a different portion of itself.

**Data quality tab:**

> This tab counts what the other three exclude: 35,816 meals, 2,021 items excluded as non-meals,
> 10,153 rejected rows, and the share of item-years with no calorie value at all, 17.3 percent,
> computed live.

---

## 5. Advanced SQL and performance (5:00–6:00) — cut this first if short

**Show:** `sql/07_advanced_queries.sql` and the EXPLAIN output.

> We measured before we optimised. `EXPLAIN (ANALYZE, BUFFERS)` before and after the indexes,
> a materialized view that precomputes minutes per meal and activity, and LATERAL queries for
> per-restaurant top-N, which a plain join does badly.

---

## 6. Honesty about the limits (6:00–6:40)

**Show:** the Assumptions block in the Data quality tab.

> Four things we want to be clear about.
>
> This is a gross estimate: we do not subtract the energy you would burn anyway at rest.
> The Compendium covers ages 19 to 59. The menu data is from 2017 and 2018. And 17 percent of
> item-years have no calorie value, which we keep as null and hide, because treating a missing
> value as zero would make those meals look free.
>
> Our non-meal rule also has a cost. It looks at an item's name in any year, so "Onion Rings",
> which was sold as a substitute in one of the two years, is excluded as a side. We classify
> conservatively and we say so.

---

## 7. Why PostgreSQL, and close (6:40–7:00)

> Why PostgreSQL? The data is relational, and we needed joins, window functions, constraints that
> reject bad data at write time, and an ETL that can run twice safely. A document store would have
> given us none of that for free. Supabase gave us a hosted instance we could point the app at.
>
> That is Menu to Movement.

---

## Before recording

- [ ] The app is deployed and the URL works from a browser where you are not logged in.
- [ ] Open the Supabase project once that morning, so the free plan has not paused it.
- [ ] Re-run `05_etl.sql` once beforehand, so the live run on camera is a second run and shows zeros.
- [ ] Check the Big Mac still gives 49, 62, 66 and 132.
- [ ] Close any tab showing credentials. Never show the Secrets panel or a connection string.
