# Page allocation

Page budget is a design decision, not an afterthought. Decide it before writing a single
slide, because a 12-page deck and a 25-page deck need different evidence, not different
font sizes.

## Baseline: 15-minute conference/lab talk, `max_slides` = 12

| # | role | pages | what belongs here |
|---|---|---|---|
| 1 | `title` | 1 | title, authors, venue, one-line takeaway |
| 2 | `problem` | 1–2 | the cost, with the number that makes it matter |
| 3 | `method` | 1–2 | the mechanism and the figure that shows it |
| 4 | `result` | 4–6 | one claim + one figure/table per page |
| 5 | `comparison` | 0–1 | only if the paper has a head-to-head table |
| 6 | `limitation` | 1 | the authors' own stated limits |
| 7 | `conclusion` | 1 | the opening question answered in two lines |

Results get **40–50% of the pages**. A deck with two results pages and four method pages
is a methods lecture, not a paper talk.

## Other budgets

| Slot | `max_slides` | Shape |
|---|---|---|
| 5-minute flash talk | 5–6 | title · problem · method · one result · conclusion |
| 10-minute talk | 8–10 | drop comparison, keep 3 results pages |
| 20-minute talk | 16–20 | add one mechanism page and one ablation page |
| 45-min seminar | 25–30 | add setup detail, ablations, and 3–5 backup pages |
| Short paper (4 pages) | 6–8 | usually one figure and one table only; do not pad |

## Rules when the budget is tight

1. **Cut pages, never font sizes.** Body text below 11pt means the page is carrying two
   claims.
2. **Merge by claim, not by section.** "Setup + Dataset" can be one page; "Results A" and
   "Results B" cannot if they support different conclusions.
3. **Backup pages are free.** If the case counts only presented pages, put extra tables and
   proofs in a `role: backup` section at the end and say so in the notes.
4. **When the paper has one figure**, the results section is that figure read three ways
   (overall, ablation, failure case) — three claims, one image, three evidence entries.

## Talk time

`notes.seconds` is the planned delivery time per slide. The checker compares the total with
the case's `duration`. Rule of thumb: 40–60 s per content page, 20–30 s for a section or
title page. If the total overshoots, cut a page — do not speed up.
