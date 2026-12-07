# Design: the tray and the findings tab

Date: 2026-12-06. Status: approved by Gustavo in chat (2026-12-06) and built in the Dash app on branch `dash-port`: the tray and the "What changed" tab. This document says `st.session_state` and `ui.bars` where the Dash app uses a session store and `dash_views`.
Reviewed once by an independent reader before it was handed over; the calls made
in response are marked "our call" below.
Slice: the app (Bruno), with new SQL that Gustavo and Pedri should read.

## Why we are doing this

The app works and is accurate, but it answers one question four times. The Meal
tab turns one item into minutes; Compare chains applies the same formula to a
median; Explore inverts it; Data quality is about our ETL, not about food.
Nobody learns anything they did not already suspect.

Meanwhile the database holds a great deal we never show. For 2018 meal rows:
sodium, carbohydrates, protein, sugar, total fat and fibre are present in about
85% of rows, and 19,507 of the 20,474 rows that have calories have all five of
the ones we care about. 13,577 items appear in both 2017 and 2018 with calories
in each year. The Compendium's 1,111 activities sit in 22 groups, of which we
use four activities from two groups.

Two audiences, and they want the same thing from different directions:

- **A person choosing what to eat** wants to price a real order, not one item,
  and wants the cost in something they actually do.
- **The professor** wants derived information and SQL worth the 20% and 30% it
  carries. A finding the data does not hand over for free is worth more than a
  fourth restatement of the formula.

## Goals

1. Let someone price a whole order, not a single item, and see what is in it.
2. Give one finding the reader could not have guessed, produced by SQL that has
   to be thought about.
3. Keep every number live, every assumption labelled, and the existing verified
   numbers untouched.

## Non-goals

- No schema change, no ETL change, no new table (CLAUDE.md rule 3). Everything
  here is a query over what is already loaded.
- No login, no saving a tray between visits, no user accounts.
- No per-person calorie targets, no "you should eat" advice.
- Not touching `calc.py`'s formula, nor the five graded queries in
  `sql/03_queries.sql`.

## Anti-goals (what would make this a failure even if it ran)

- **Precision we do not have.** The estimate is gross, the data is 2017-2018,
  the Compendium covers ages 19-59. A tray that totals to "1,847 kcal, 231
  minutes" and says nothing else is worse than the current app, because it
  looks authoritative.
- **A finding that is an artefact.** See the serving-size problem below. Showing
  "Dairy Queen added 6,350 calories to a cake" as a menu change would be a
  factual error in front of the professor.
- **Health advice.** Nothing on the page tells anyone what to eat.

## Constraints

- Feature freeze 2026-12-07, video 2026-12-08, final URL and write-up 2026-12-11.
- Supabase free plan: no indexes we have not measured, queries must stay inside
  the 20-second `statement_timeout` the app sets.
- Query rules for meal views stay as they are: year 2018, `calories > 0`,
  `m.is_meal`. Starbucks is excluded from anything that compares the two years
  (3,849 items in 2017 against 655 in 2018 is a survey change, not a menu).
- `queries.py` keeps its shape: one function per query, bound parameters, `ttl`
  on every call. New SQL is also written into `sql/` so it can be run and graded
  outside the app.
- Tests must pass without a database before any push.

## Approaches we considered

**A. Deepen the Meal tab only.** A tray, the nutrients, the distance, the wider
activity list. Most useful to a real person, least interesting to a grader: it
is still the same formula, applied to a sum.

**B. A findings tab only.** Year-over-year change, rankings, the serving-size
artefact. Best for the 20% and 30%, but the app stays something you read rather
than use, and the person choosing dinner gets nothing new.

**C. Both, each cut back.** Chosen. The two serve the two audiences and do not
depend on each other, so either can ship alone if the freeze arrives early.

Averages are over every paired item of a chain, not only the ones that moved
(our call: averaging only the movers inflates every chain and hides how much of
a menu stayed put), and `m.is_meal` applies here as it does everywhere else in
the app. All four judgement calls on this tab are labelled on the page: the 3x
ratio, the 50 kcal threshold, the 20-item cutoff, and the Starbucks exclusion.

Order is explicit and not negotiable under time pressure: **the tray first**,
then the findings tab. Two half-finished features on 2026-12-07 would be worse
than one finished one.

## What gets built

### Part 1: the tray (Meal tab)

The Meal tab stops being "one item" and becomes "your order".

- Items are added to a tray held in `st.session_state`. The tray shows each
  item with its chain and calories, and a way to remove one. An empty tray
  shows the tab exactly as it works today, with one item picked, so nothing is
  lost for a reader who does not notice the tray.
- Totals: calories, and minutes for the four default activities, from the same
  `calc.minutes_needed` the app already uses. The `<1` rule still applies.
- **What is in it**: sodium, sugar, protein, total fat and fibre, summed over
  the tray, each shown both as the amount and as a share of a labelled daily
  reference value. The reference values are a labelled assumption, written in
  one place in `calc.py`, with the source named on the page (FDA daily values
  for adults: sodium 2,300 mg, added sugars 50 g, total fat 78 g, fibre 28 g,
  protein 50 g). If an item in the tray is missing a nutrient, the panel says
  how many items it could not count rather than treating the gap as zero. The
  same line covers items that fail the plausibility rule CLAUDE.md sets for
  derived queries, `protein * 4 <= calories` (our call): an impossible value is
  not summed, and the reader is told it was left out. That makes four labelled
  assumptions, not three.
- **Distance, not only minutes.** Alongside walking minutes, the tray shows the
  distance that walk covers. This is the one piece of prior art we are copying
  on purpose: in the 2013 *Appetite* study, a menu labelled with miles to walk
  led to fewer calories ordered (826 kcal) than minutes to walk (916) or
  calories alone (927), and 82% of participants preferred an activity label to
  calories alone. A 2015 PLOS ONE study found a smaller and less clean effect,
  and a later meta-analysis found none; the README should say that, because
  "we copied a labelled result and know its limits" reads better than "we found
  a neat trick". Speed is a labelled assumption (5 km/h), not a derived number.
  It is stated on the page as independent of the MET (our call): the walking
  card is Compendium activity 17160, "walking for pleasure", which carries no
  pace, so the minutes and the distance come from different places and the page
  has to say so. The alternative, swapping in a paced walking activity, would
  change the MET and break the verified Big Mac check, so we are not doing it.
- **Burn it with what you already do.** A picker for the 22 Compendium groups
  (`activity.major_heading`), then an activity inside the chosen group. This is
  one new query and it opens up housework, occupation, dancing, bicycling and
  the rest of the 1,111 rows the app has always had and never shown.

### Part 2: the findings tab, "What changed"

One tab, one real question: **did the same dish get bigger between 2017 and 2018?**

13,577 items are in both years with calories in both, Starbucks excluded. Of
those, 8,553 did not move at all, 2,494 went up, 2,530 went down, and 2,105
moved by 50 kcal or more. These figures were measured against the live database
on 2026-12-06; the page recomputes them on every load, and no number from this
document is to be copied into the README or the video script.

They are also worth one sentence of provenance, because the review of this
document could not reproduce them from the source CSV. The reason is that
`Calories` in the CSV is text, and 3,773 of its values carry a thousands
separator ("7,480"). Reading the column without stripping that separator turns
every four-digit item into a null, which is exactly the set of items that moves
the most: it drops the paired count from 16,880 to 15,474 and flips Famous
Dave's average from +86 to -2. Our ETL parses the column properly, so the
database is the source we trust here, not a quick read of the CSV.

The naive query is wrong, and that is the content. Its ten largest movements are
all unit changes, not menu changes:

| Chain | Item | 2017 | 2018 |
|---|---|---|---|
| Little Caesars | 3 Meat Treat Pizza | 2,680 | 330 |
| Dairy Queen | Oreo Blizzard Cake, 10 in | 560 | 6,870 |
| Friendly's | Buttermilk Pancakes w/ Pork Sausage | 8,020 | 970 |

A whole pizza became a slice; a slice became a whole cake. So the tab shows two
things side by side: the movements that survive a rule, and the ones the rule
removes, named as what they are.

**The rule** (ours, and stated on the page): a pair is treated as a probable
serving-size change, not a menu change, when the larger value is at least three
times the smaller. The threshold is a judgement call, written in one place, and
the page says how many pairs it removes so the reader can see its cost. This is
the honest version of CLAUDE.md's "flag it and propose a rule, do not silently
drop rows".

What the tab shows, all live:

1. The four counts above (unchanged, up, down, moved by 50 or more).
2. The chains whose paired items moved most on average, with at least 20 paired
   items, as a bar chart through `ui.bars`. The Capital Grille is down 110 kcal
   on average across 71 items; Famous Dave's is up 86 across 116.
3. The largest surviving movements, as a table, with both years and the delta.
4. The pairs the rule removed, in an expander, so the artefact is visible rather
   than hidden.

This is a self-join over `item_year` with aggregate filters, which is the kind
of query the course is actually about.

## What is left to the builder

- Where the tray sits on the page, and how an item is added and removed.
- Whether the nutrient panel is metrics, a table, or bars.
- Element keys, caching `ttl` values, and how the new queries are split between
  `queries.py` functions.
- The wording on the page, within CLAUDE.md rule 6 (English, simple, "we").
- Whether the new SQL goes into `sql/03_queries.sql` or a new numbered file;
  Gustavo and Pedri own `sql/`, so ask before changing a graded file.

## How we will know it worked

- The Big Mac check in CLAUDE.md still gives 49, 62, 66 and 132 minutes.
- A tray of one item gives exactly what the single-item view gives today.
- Every number on both new surfaces comes from a query, and the three
  assumptions (daily values, walking speed, the 3x rule) are labelled where
  they are used.
- Tests pass without a database, and the fake connections cover an empty tray,
  a tray with a missing nutrient, and a year pair the rule removes.
