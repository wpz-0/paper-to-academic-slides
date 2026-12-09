---
name: paper-to-academic-slides
description: >-
  Turn a research paper (PDF/DOCX/text) into an editable academic slide deck that a
  scientist can actually present: one claim per page, every claim tied back to a
  figure/table/section of the paper, speaker notes that add information instead of
  repeating the slide, layout fitted inside the given template, plus a page-level
  evidence map and rendered previews. Use when the task is 论文转PPT / 论文转学术汇报 /
  paper to slides / paper to presentation / 组会汇报 / 文献汇报 / 制作学术PPT /
  make slides from this paper / turn this PDF into a talk / build a deck from a
  manuscript, or when a case asks for an editable .pptx with evidence mapping and
  speaker notes. Handles a supplied template or starting deck, fixed slide-count and
  time limits, and reports honestly when a figure cannot be extracted or a claim
  cannot be verified.
---

# Paper → Academic Slides

A paper is a continuous argument. A deck is a sequence of **discrete claims**, each of
which must survive three questions: *what does this page assert, what in the paper
supports it, and can the audience read it from the back row*. This skill turns one paper
into that sequence and keeps the receipts.

The pipeline is deliberately split: **you** do the thinking (mainline, page claims,
evidence assignment, notes); **the scripts** do the typing, fitting, rendering and
checking. Do not hand-write OOXML, and do not paste paper paragraphs into slides.

---

## 0. Read the case first — it overrides every default here

```bash
cat /input/case.json          # case_id, paper, template, audience, duration, slide limit, output_contract
cat /input/task.md 2>/dev/null || cat task.md
ls -R /input | head -50
```

Extract, in this order of authority: **(1)** `task.md` / the case's own instruction text,
**(2)** `case.json` fields, **(3)** the defaults in this file. If the case names an
`output_contract`, `result.json` must contain **every** field of it — `make_result.py`
does that mechanically and lists anything it could not fill under `unresolved_fields`;
never delete that list to look cleaner.

Budget the talk before you design pages: `duration_min` and `max_slides` decide how many
results pages you can afford. If the case gives no limit, use 10–14 content pages for a
15-minute talk.

---

## 1. Extract the paper into a checkable source (1 script call)

```bash
SKILL_DIR=<directory containing this SKILL.md>
mkdir -p /app/work /app/output
python "$SKILL_DIR/scripts/extract_source.py" --input /input --out /app/work
```

Read `/app/work/source.json`. It gives you, per page: the text, detected headings, caption
lines (`Figure 3: …`), the extracted figure images, and a **numeric inventory** of every
number in the paper. This file is the only legitimate source of slide content.

If it prints `EXTRACT_FAILED`, read the error: encrypted PDF → try the password from the
case, else report `partial`; scanned PDF with no text layer → say so and build pages only
from captions/OCR if an OCR tool exists; otherwise produce an honest partial deck and put
the limitation in `result.json.uncertainty`.

---

## 2. Extract the mainline (thinking, no script)

Answer these six questions **from the paper itself**, in one short phrase each. Write them
into `outline.json → mainline`. They are the spine; every page must hang off one of them.

| Field | Question | Test |
|---|---|---|
| `problem` | What is broken / unknown? | A sentence a non-expert can repeat |
| `gap` | Why did existing work not solve it? | Names the limitation, not "few studies" |
| `approach` | What is the one mechanism introduced? | One clause, no adjective soup |
| `key_evidence` | Which 1–3 results carry the claim? | Each maps to a figure/table |
| `conclusion` | What is now known that was not before? | Same claim as the results, not bigger |
| `limitations` | What does the evidence **not** cover? | Must appear in the paper's own limitations/discussion |

Rules that separate a real mainline from a paragraph shuffle:

- The deck's order is **argument order**, not section order. A paper's "Related Work" is
  usually one slide, or zero.
- One page = **one claim**, written as a full assertion in the title
  ("Routing cuts memory 41% at 128k tokens"), never a label ("Results").
- A page with no evidence pointer is a page you may not keep.
- Never promote a schematic, an architecture diagram or a toy example into "experimental
  data". If the source figure is a diagram, the page claim must say "scheme", not "result".
- Distinguish the paper's own numbers from numbers it quotes from other work; a page about
  baselines must attribute them.

---

## 3. Allocate pages before writing them

For a `max_slides = N` deck, spend the pages like this (adjust to the paper, keep results ≥ 40%):

| Role | Pages | Content |
|---|---|---|
| `title` | 1 | Title, authors, venue, one-line takeaway |
| `problem` | 1–2 | The cost/gap, with the number that makes it hurt |
| `method` | 1–2 | The mechanism + the figure that shows it |
| `result` | 40–50% of pages | One claim + one figure/table per page |
| `comparison` | 0–1 | Only if the paper has a head-to-head table |
| `limitation` | 1 | The paper's own stated limits |
| `conclusion` | 1 | Answer the opening question in two lines |

Cut, do not shrink: if you are over budget, delete the weakest result page instead of
pushing four bullets into a 9pt box.

---

## 4. Write `outline.json` (the only file you author by hand)

Copy `templates/outline_template.json` and fill it. Schematic:

```json
{
  "case_id": "from case.json",
  "deck": {"title": "", "subtitle": "", "authors": "", "venue": "", "language": "en"},
  "mainline": {"problem": "", "gap": "", "approach": "",
               "key_evidence": [""], "conclusion": "", "limitations": [""]},
  "evidence": [
    {"id": "E1", "kind": "figure", "locator": "Figure 3", "page": 5,
     "verbatim": "up to 25 words copied exactly from the paper", "note": "conditions"}
  ],
  "slides": [
    {"id": "s03", "role": "result", "layout": "figure_left",
     "claim": "One-sentence assertion that this page proves",
     "bullets": [{"text": "short phrase", "level": 0}],
     "evidence": ["E1"],
     "notes": {"transition": "", "emphasis": "", "backup": "", "seconds": 45}}
  ]
}
```

**Evidence entry rules** (this is the graded core):

1. `locator` must be a string that literally appears in the paper: `Figure 3`, `Fig. 3`,
   `Table 2`, `Section 4.1`, `p. 7`, `Eq. (3)`. Copy it from `source.json`, do not
   normalise it yourself.
2. `verbatim` is an exact quote (≤ 25 words) from the sentence that carries the claim.
   If you cannot quote it, you do not have evidence — change the claim.
3. `kind` ∈ `figure | table | equation | section | quote | data`. A diagram is `figure`,
   and the slide must call it a scheme.
4. Every slide lists ≥ 1 evidence id; every id exists in `evidence[]`; no orphan ids.
5. Numbers on a slide must be copy-pasted from the paper with their unit. Never round,
   never re-derive, never convert (41% stays 41%, do not write 0.41).

**Notes rules** — notes are the script, the slide is the poster. Fill three fields, each
one sentence, none of them repeating the slide text:

- `transition`: the sentence that gets you from the previous page onto this one.
- `emphasis`: the one thing to land verbally (a condition, a caveat, a surprise).
- `backup`: the evidence you would show if asked a hard question (figure number, table,
  section) — this is what makes the deck defensible in Q&A.

`layout` ∈ `title | bullets | two_column | figure_left | figure_right | figure_full |
table | quote | section`. Use `figure_*` when the page's evidence is a figure; use `table`
only when the numbers are the point.

---

## 5. Build, check, render, report (3 script calls)

```bash
python "$SKILL_DIR/scripts/build_deck.py" --case /input/case.json \
    --outline /app/work/outline.json --source /app/work/source.json --out /app/work
python "$SKILL_DIR/scripts/check_deck.py" --outline /app/work/outline.json \
    --source /app/work/source.json --case /input/case.json \
    --layout /app/work/layout_report.json --out /app/work/qa.json
python "$SKILL_DIR/scripts/render_preview.py" --deck /app/work/deck.pptx --out /app/work/preview
python "$SKILL_DIR/scripts/make_result.py" --case /input/case.json \
    --work /app/work --out /app/output
```

`build_deck.py` uses the case's template when one is supplied (it inherits the master,
theme fonts and colours, and reuses the template's own layouts instead of painting over
them), fits every text block by estimation and shrinks only inside `[min_pt, max_pt]`,
writes notes into the notes pane, and records every auto-fit, truncation and substitution
in `layout_report.json → changes`.

`check_deck.py` re-derives four things independently and **exits non-zero** when something
is wrong: numbers on slides that do not occur in the paper, evidence locators that cannot
be found in the extracted text, speaker notes that duplicate the slide, and slide-count or
time budget overruns. **A non-zero exit must be fixed in `outline.json`, then rebuilt** —
do not edit the checker, do not lower the thresholds, do not delete the offending page
unless the claim really is unsupported.

If `qa.json` reports `needs_fix`, the loop is: fix `outline.json` → rebuild → recheck. Two
iterations is normal; if a claim cannot be verified after two attempts, delete the claim
and record it in `uncertainty`.

Copy the final deck and previews next to `result.json`:

```bash
cp /app/work/deck.pptx /app/output/ 2>/dev/null
cp -r /app/work/preview /app/output/preview 2>/dev/null
cp /app/work/evidence_map.json /app/work/qa.json /app/work/layout_report.json /app/output/ 2>/dev/null
```

`result.json` must carry `case_id`, the deck path, the evidence map, the preview/export
paths, `status` (`success` / `partial` / `failed`), `sources`, `uncertainty` and `changes`.
A partial result that names its limits scores higher than a "complete" result that hides
them.

---

## 6. Failure handling

| Symptom | What to do |
|---|---|
| `EXTRACT_FAILED`, encrypted PDF | Try the case's password; otherwise build from whatever text is available, `status: partial`, name the limit |
| Scanned PDF, no text layer | Use an OCR tool if the environment has one; else only captions/headings may be used, never invented body text |
| Figure image missing | Keep the page, print the caption + an explicit "figure not extractable" note, record `figure_unavailable` in changes |
| Table too large for one page | Show the rows that carry the claim, move the rest into notes with the table locator; record `table_truncated` |
| Text overflows at minimum font | Split the claim into two pages or cut a bullet — never below 11pt body text |
| Template has no matching layout | Use its `blank` layout; keep theme fonts/colours; record the substitution |
| Template itself unreadable | Fall back to the generated academic theme and record `template_unreadable` |
| `python-pptx` missing | `build_deck.py` automatically writes a minimal valid OOXML deck (`pptx_min.py`) and records the fallback |
| No LibreOffice / no renderer | Preview falls back to a labelled Pillow mock-up; `result.json` must say the preview is not an Office render |
| Case asks for a field this skill cannot produce | Leave it `""`, keep it listed in `unresolved_fields`, explain in `uncertainty` |

---

## 7. Definition of done

Before you stop, all of these must be true:

1. `result.json` exists, contains every `output_contract` field plus `case_id`, and its
   `status` matches reality.
2. `deck.pptx` opens, has the required number of slides, uses the supplied template's
   layouts, and every slide has notes in the notes pane.
3. `qa.json` says `pass`, or every remaining issue is explained in `uncertainty`.
4. Every slide's claim appears in `evidence_map.json` with a locator that the checker
   found in the paper.
5. Preview images exist and you have actually looked at the ones for the densest pages.
6. Nothing on a slide is a number, unit, method name or attribution you did not read in
   `source.json`.

---

## Files

| Path | Purpose |
|---|---|
| `scripts/extract_source.py` | paper → `source.json` (text, headings, captions, figures, numeric inventory) |
| `scripts/build_deck.py` | `outline.json` → editable `.pptx` + notes + `evidence_map.json` + `layout_report.json` |
| `scripts/check_deck.py` | independent numeric / evidence / notes / budget audit → `qa.json` |
| `scripts/render_preview.py` | `.pptx` → PDF → PNG (LibreOffice), or a labelled mock-up fallback |
| `scripts/make_result.py` | builds `result.json` with every `output_contract` field |
| `scripts/pptx_min.py` | emergency OOXML writer when python-pptx is unavailable |
| `src/reproduce.py` | one-shot runner for steps 1 and 5 (refuses to invent `outline.json`) |
| `requirements.txt` | python-pptx, PyMuPDF, Pillow, python-docx |
| `templates/outline_template.json` | copy this to start `outline.json` |
| `reference/evidence_rules.md` | what counts as evidence, locator syntax, quoting rules |
| `reference/page_allocation.md` | page budget for 5/10/20-minute talks and for short papers |
| `reference/failures.md` | the seven failure modes this skill is designed to avoid |
| `examples/` | a worked mini example (marked as an example, not a case answer) |

Dependencies: Python 3.9+, `python-pptx` (≥ 0.6.21), `PyMuPDF`, `python-docx` (only for
.docx input), `Pillow`, LibreOffice (only for a true PDF/PNG render). Everything except
LibreOffice degrades gracefully and is reported in `result.json`.
