# Video script review (Dec 7, 2026)

Reviewed with the `technical-video-script` skill against `docs/video_script.md` (commit 1c3634a).
Format: faceless screen recording with an AI voice, for a course grade (database design and querying
30%, ETL 25%, derived information 20%, app 15%). No number was changed.

| # | Beat | Function | Status |
|---|---|---|---|
| 0 | Title card | Ceremony (5 s) | ok |
| 1 | The question | Opening | medium risk, fixed |
| 2 | Data and model | Argument | medium risk, fixed |
| 3 | The ETL | Argument | high risk, fixed |
| 4 | Derived information | Argument | medium risk, fixed |
| 5 | Performance | Argument | ok (cuttable) |
| 6 | Limits | Argument | ok |
| 7 | Why PostgreSQL, close | Close | medium risk, fixed |

## High risk: beat 3, four ideas in one beat

Rejects, reconciliation, idempotency and the drift story were one 88-second beat over one SQL file. A
listener loses track of which proof is on screen. Split into 3a (rejects and the check), 3b (the
repeat run) and 3c (what the ETL caught), each with its own Show line and starting state. The
narration is unchanged.

## Medium risk: beat 1, no roadmap and one deictic line

- Original: "Every number on this screen comes from a live query..."
- New: "Every number in the app comes from a live query..." It still works with the screen off.
- Added: "In the next six minutes: how we modeled the data, how the load checks itself, and what the
  app derives from it." This tells the grader where each part of the rubric will come.

## Medium risk: beat 2, a sentence too long to say in one breath

- Original: "So the facts that never change live in the menu item table, and the facts that change by
  year live in a separate item year table, one row per item per year."
- New: "So the facts that never change live in one table, menu item. The facts that change by year live
  in another, item year, with one row per item per year."

## Medium risk: beat 4 read as a feature tour

Four tabs in a row, each described by what it shows. The rubric grades querying, so each tab now names
the SQL behind it, checked against `queries.py`:

- Compare chains: added "The median comes straight from PostgreSQL's percentile function, not from Python."
- Explore: "the app shows the largest meal from each chain that still fits" became "One query with
  distinct on picks the largest meal from each chain that still fits."
- What changed: "compares each item with itself across the two years" became "joins the item year
  table to itself, so each item is compared with its own other year."

## Medium risk: beat 7, the URL as an AI voice would read it

- Original: "Find it at menu-to-movement dot onrender dot com."
- New: "It is live at menu dash to dash movement, dot on render, dot com." Listen to it once, because a
  voice may still read the hyphens as spaces.

## Added to the script

The promise sentence, a chapter list, AI voice notes (try two or three voices, plus words to respell if
they are misread), and a runtime estimate that includes dead time.

## Not changed

Beats 0, 5 and 6 flow and need nothing. The cut order (5, then 6) still delivers the promise.

## For the recording, not the script

The webreel clips are shorter than their narration: `s4-tabs` is about 14 s against about 70 s of
narration. Hold each tab for about 15 s in `video/webreel.config.json`, or stretch the clip in the edit.
