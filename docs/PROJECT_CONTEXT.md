# Menu to Movement: Project Context and Task Assignments

Updated: Dec 4, 2026 · Repo: https://github.com/gustavopennagiesb-ncf/menu_to_movement_app · Course: IDC 5130 Databases for Data Science (New College of Florida, Fall 2026)

Team: Gustavo, Pedri, Bruno, Juan Maya

The scripts and verified results now live in the repository itself: `sql/` and `docs/advanced_sql_results.md`.
The older working doc is at https://claude.ai/artifact/BcCgCGfLWiKCKazG42G8oL (team only; the repository is the source of truth).

---

## 1. What we are building

**Question:** How many minutes of exercise does a restaurant meal cost?

**Formula:** `minutes = kcal / (MET x weight_kg) x 60`

**Deliverable:** a PostgreSQL database on Supabase plus a Streamlit app that queries it live and shows the derived minutes.

**Data sources**

| Source | What it is |
|---|---|
| NYC DOHMH MenuStat Historical CSV | 65,219 rows, 49 columns, years 2017-2018, 96 restaurant chains |
| 2024 Adult Compendium of Physical Activities | 1,111 activities with MET values (parsed from PDF to `compendium_2024.csv`) |

**Example check (Big Mac, McDonald's, 2018, 70 kg):** 49 min competitive soccer, 62 min jogging, 66 min casual soccer, 132 min walking.

## 2. Grading rubric

| Category | Weight |
|---|---|
| Database design and querying | 30% |
| ETL (loading and transformation) | 25% |
| Derived information and accuracy | 20% |
| App | 15% |
| Database selection (why PostgreSQL) | 5% |
| Written explanation | 5% |

## 3. Deadlines

| Date | What |
|---|---|
| Nov 5 | Milestone 1 (done) |
| Nov 19 | Milestone 2: loading, transformation, queries (done) |
| Dec 3 | Working application checkpoint: show the app with live queries, then mark Done (confirm it was marked) |
| **Dec 8** | **Video due** |
| **Dec 11** | **Final app URL and write-up due** |

## 4. Where we are

Done and verified on Supabase:

- 3NF schema: `restaurant`, `food_category`, `menu_item` (never changes by year), `item_year` (changes by year), `activity`.
- Idempotent ETL (staging -> final tables). Second run inserts 0 and updates 0.
- Reconciliation check: 65,219 read = 55,066 loaded + 10,153 rejected. Every rejected row is stored with a reason in `etl_rejects`.
- 5 working queries in `03_queries.sql`.
- Minimal Streamlit app that reads Supabase live, now redesigned (four tabs, charts, cards): see `docs/superpowers/specs/2026-12-04-app-visual-design.md`. `is_meal` flag done (35,816 meals, 2,021 non-meals).

Not done yet (Dec 6): deploy on Streamlit Community Cloud, record the video, run `07_advanced_queries.sql` once on
Supabase, and tighten Row Level Security. Indexes with EXPLAIN, the materialized view, the `is_meal` flag and the
README write-up are done. See `docs/STATUS.md`, which is kept current.

## 5. Known limitations (must appear in the app and write-up)

- About 17% of loaded items (9,520 of 55,066) have NULL calories. We keep them NULL, never zero, and hide them in the app.
- Starbucks has 3,849 items in 2017 vs 655 in 2018. Do not compare years for that chain.
- Some add-ons were classified as meals. Fixed with the `is_meal` flag, recomputed on every ETL run (35,816 meals, 2,021 non-meals).
- Some protein values are impossible. Derived queries keep the filter `protein * 4 <= calories`.
- The formula is a gross estimate (it does not subtract resting metabolism). The Compendium covers ages 19-59.
- Data is from 2017-2018.
- The Compendium PDF lists 1,114 activities and we parsed 1,111. We need to find the 3 missing or document them.
- Supabase free plan: pauses after 1 week idle, no backups, RLS shows UNRESTRICTED.

## 6. Task assignments

Each person owns one slice of the rubric. Please reply in the group chat with "got it" and an ETA.

### Gustavo: Data model and ETL (rubric: design 30%, ETL 25%)

- [x] `is_meal` flag created and validated. The column is in `04_final_schema.sql` and `refresh_is_meal()` runs as the last step of `05_etl.sql`; `06_is_meal.sql` holds the tests. The snippet `05b_etl_is_meal_step.sql` was applied and deleted. (Dec 6)
- [ ] Test edge cases (bad keys, duplicates, NULLs) and re-run the ETL twice, recording the counts. (Dec 6)
- [ ] Check the 3 missing Compendium activities. (Dec 6)
- [ ] Deliver: updated `04_final_schema.sql`, `05_etl.sql` and an ETL test log.

### Pedri: Advanced SQL and performance (rubric: querying, part of 30%)

- [ ] Write a LATERAL query and a materialized view (minutes per item and activity). (Dec 6)
- [ ] Add indexes. Run `EXPLAIN (ANALYZE, BUFFERS)` before and after. (Dec 6)
- [ ] Write 5-8 more queries that feed the app. (Dec 7)
- [x] Delivered as `sql/07_advanced_queries.sql`, with the plans and a reading of each in `docs/advanced_sql_results.md`. Still to run once on Supabase.

### Bruno: Streamlit app (rubric: app 15%)

- [ ] The app code is built (see `app.py`, `docs/superpowers/plans/2026-12-04-app-redesign.md`). Review it, run it with your own `secrets.toml`, and polish the look. (Dec 6)
- [ ] Use `st.connection("sql")` with an explicit `ttl`. Show the limitations from section 5 in the app. (Dec 6)
- [ ] Deploy on Streamlit Community Cloud with the Secrets panel. (Dec 7)
- [ ] Deliver: public app URL and the `app/` folder.

### Juan Maya: Accuracy, write-up, repo, video (rubric: derived info 20%, selection 5%, write-up 5%)

- [ ] Verify the formula and units against the Compendium, and document assumptions (gross vs net, ages 19-59). (Dec 6)
- [x] GitHub repo created (see link at the top). Add `sql/` scripts 03, 04 and 05 from the doc appendices. (Dec 5)
- [ ] Review the "why PostgreSQL" part of the README (database selection is graded individually; the Excel form was submitted Nov 3). (Dec 8)
- [ ] Write the video script (Dec 6), record the video (Dec 7), submit (Dec 8).
- [ ] Draft the final write-up. (Dec 9-10)
- [ ] Deliver: README, write-up, video.

### Everyone

- Review one other person's work before Dec 7 and report blockers in the group chat the same day.
- Test the deployed app on Dec 7. Feature freeze after that.

## 7. Team rules

- **Credentials:** never paste database passwords or connection strings in chat, docs or code. Use environment variables locally and Streamlit Secrets in deployment.
- **GitHub:** add `.env`, `.streamlit/secrets.toml` and `.venv/` to `.gitignore` before the first commit.
- **SQL scripts:** comments and output aliases in English. Keep scripts re-runnable (`create ... if not exists`, `ON CONFLICT`). Tell the group before changing a table.
- **Run order in the Supabase SQL Editor:** `04_final_schema.sql`, then `05_etl.sql` (run twice, second run must show 0 inserted and 0 updated), then `03_queries.sql`.
- **Supabase:** open the project at least once a week so the free plan does not pause it.

## 8. Open question: team size

The course guide says: "work alone or form a team of up to three." We are four, so this must be resolved with the professor before Dec 11. Gustavo will write to the professor. If the answer is 3, Juan Maya's writing and video tasks merge into Gustavo's and Bruno's slices and Pedri's slice stays as is.
