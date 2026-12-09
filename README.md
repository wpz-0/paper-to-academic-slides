# paper-to-academic-slides

A Skill that turns one research paper into an **editable, presentable academic deck** with a
**page-level evidence map**, instead of pasting the paper's paragraphs into text boxes.

It was written for the Agentic Science Playground challenge `ppt-c7b80f0d` (论文转学术 PPT),
where the deliverable is the Skill itself and the platform runs it on three fixed cases.

---

## 1. What it produces

For one case (a paper + optional template + constraints) it produces, under `/app/output`:

| Artifact | What it is | Why it exists |
|---|---|---|
| `deck.pptx` | Editable deck built from the supplied template's own layouts | The deliverable: openable, editable, playable |
| `evidence_map.json` | Per slide: claim, role, and each cited figure/table/section with page, quote and a verified flag | Lets a reviewer check a page in under a minute |
| `layout_report.json` | Theme inherited, per-slide font sizes and fit status, and every auto-fit / truncation / substitution | Makes the typesetting decisions auditable |
| `qa.json` | Independent audit: numeric fidelity, evidence locators, note redundancy, slide/time budget | Catches the failure modes before a human does |
| `preview/slide_*.png` (+ PDF when LibreOffice exists) | Real render, or a clearly labelled mock-up when no renderer is installed | Proves the deck actually looks like something |
| `result.json` | Every `output_contract` field of the case + `case_id` + status, sources, uncertainty, changes | The machine-readable contract |

## 2. Install

```bash
python -m pip install "python-pptx>=0.6.21" PyMuPDF Pillow python-docx
# optional, only for a true PDF/PNG render:
sudo apt-get install -y libreoffice-impress   # or brew install --cask libreoffice
```

No network access is needed at run time. No API keys. Nothing is downloaded during a case.

Tested with Python 3.13 / python-pptx 1.0.2 / PyMuPDF 1.28 / Pillow 13. The code paths are
guarded for older versions: if `python-pptx` is missing entirely, `scripts/pptx_min.py`
writes a minimal but valid OOXML package so the deck is still a real `.pptx`.

## 3. Quick start

```bash
SKILL_DIR=/path/to/this/directory
mkdir -p /app/work /app/output

python "$SKILL_DIR/scripts/extract_source.py" --input /input --out /app/work
#   -> /app/work/source.json  (+ /app/work/figures/*.png)

# author /app/work/outline.json  (copy templates/outline_template.json)
#   mainline + evidence[] + slides[]  -- this is the intellectual step

python "$SKILL_DIR/scripts/build_deck.py" --case /input/case.json \
       --outline /app/work/outline.json --source /app/work/source.json --out /app/work
python "$SKILL_DIR/scripts/check_deck.py" --outline /app/work/outline.json \
       --source /app/work/source.json --case /input/case.json \
       --layout /app/work/layout_report.json --out /app/work/qa.json
python "$SKILL_DIR/scripts/render_preview.py" --deck /app/work/deck.pptx --out /app/work/preview
python "$SKILL_DIR/scripts/make_result.py" --case /input/case.json \
       --work /app/work --out /app/output
```

Six commands, four of them mechanical. A full case runs in well under the 900 s budget; the
model spends its requests on the mainline and the page claims, not on typesetting.

All five mechanical steps are also wrapped by one entry point:

```bash
python src/reproduce.py --case-dir /input --outline /app/work/outline.json \
       --work /app/work --out /app/output
# exit 0 ok · 2 outline missing (the intellectual step is yours) · 3 source unreadable
#      4 build failed · 5 preview failed · 6 self-check found issues
```

### Input

`--input` may be a `.pdf`, a `.docx`, a `.txt`/`.md`, or a directory (the first document
found is used). A PDF is parsed with its real text layer — no pre-extracted answer is
assumed. Page numbers, headings, caption lines and embedded images are captured.

### Template

If the case supplies a `.pptx` template (or a starting deck), `build_deck.py` opens it and
reuses its slide layouts, so the master, theme fonts, theme colours, footer style and page
size are inherited rather than repainted. Unedited starter slides are removed. If the
template cannot be read, the run falls back to a built-in academic theme and records
`template_unreadable` in `changes`.

## 4. Method

```
paper.pdf
   │  extract_source.py
   ▼
source.json  ── text per page · headings · captions · figure images · numeric inventory
   │
   │  (model)  mainline: problem → gap → approach → key evidence → conclusion → limitations
   │  (model)  page plan: one claim per page, results ≥ 40% of pages, cut pages not font sizes
   │  (model)  evidence[]: locator + exact quote + conditions, one id per cited object
   │  (model)  notes: transition / emphasis / backup — never a restatement of the slide
   ▼
outline.json
   │  build_deck.py     → deck.pptx (layouts inherited, text fitted in [min,max] pt, notes in the pane)
   │  check_deck.py     → qa.json   (numbers · locators · note redundancy · budget)
   │  render_preview.py → preview   (soffice → PDF → PNG, or a labelled mock-up)
   │  make_result.py    → result.json (every output_contract field, honest status)
   ▼
/app/output
```

The split is the point. A generic "make slides from this PDF" prompt makes the model do
typesetting with language, which is exactly where it invents numbers. Here the model writes
a small, checkable JSON; deterministic code does the layout; a separate checker re-derives
the claims from the paper and refuses to pass a deck that drifted.

### What the checker actually verifies

| Check | Method | Failure it prevents |
|---|---|---|
| `numeric_fidelity` | every number+unit on a slide is looked up in the paper's numeric inventory | 41% silently becoming 40%, units dropped |
| `evidence` | every locator (`Figure 3`, `Table II`, `Section 4.1`) is searched in the extracted text; orphan ids are rejected | citing a figure that does not exist |
| `notes` | notes must carry `transition` and `emphasis`, and fewer than 60% of the note's words may already sit on the slide | notes that just read the slide aloud |
| `budget` | slide count vs `max_slides`, planned seconds vs `duration` | a 25-page deck for a 10-minute slot |
| `layout_fit` | per-slide fit status from the build | text squeezed to 8pt or overflowing |

A non-zero exit means: fix `outline.json`, rebuild, recheck. The thresholds are not
adjustable from the prompt — that is deliberate.

## 5. Scope and limits

**In scope:** extracting the argument from a paper, deciding page structure, keeping
figure/table/section evidence attached to each page, writing speaker notes, fitting content
into a template, exporting and rendering.

**Out of scope (and the Skill says so in `result.json` rather than pretending):**

- Judging whether the paper's science is *correct* — only whether the deck is *faithful*.
- Designing or redrawing scientific figures. Extracted images are used as-is.
- Improving the paper's prose.
- Reading a scanned PDF without an OCR tool; a page with no text layer is reported.

**Known limits**

| Situation | Behaviour |
|---|---|
| No LibreOffice | Preview becomes a Pillow mock-up, labelled in `preview_meta.json` and in `uncertainty`; the deck itself is unaffected |
| Figure is vector-only (no raster object) | A page-region crop is used and the slide caption says `[论文第N页图区裁切]` |
| Table has 20 rows | Rows that carry the claim stay on the slide, the rest move into notes with the table locator, `table_truncated` is recorded |
| `output_contract` asks for something this Skill cannot produce | The field is present but `""`, and listed in `unresolved_fields` with an explanation |
| Case gives no template | A clean academic theme (navy accent, Calibri, 16:9) is generated; every element is still individually editable |

## 6. Self-check

```bash
python scripts/check_deck.py --outline work/outline.json --source work/source.json \
       --case input/case.json --layout work/layout_report.json --out work/qa.json
```

Then confirm by hand: open `deck.pptx`, check that the title/footer look like the template,
open the notes pane on three pages, and compare one number against the paper. The checker
validates fidelity, not aesthetics — the last mile is human.

## 7. Comparing against a baseline (how to reproduce the claim)

Run the same case twice in the same container, same model, same template, same slide limit:

```bash
# A: no skill (the harness's default behaviour)         -> /app/output_baseline
# B: with this skill loaded                              -> /app/output_skill
```

Then compare, per page: (1) is the title a claim or a label, (2) does every page have a
locator, (3) does every number appear in the paper, (4) do the notes add information,
(5) does the deck still use the template's master. Count pages needing manual repair — that
is the number that matters in practice, and it is the one `qa.json` reports.

## 8. Layout of this package

```
SKILL.md                     entry point: triggers, procedure, hard rules, failure table
src/reproduce.py             one-shot runner for the five mechanical steps
requirements.txt             python-pptx, PyMuPDF, Pillow, python-docx
scripts/extract_source.py    paper -> source.json
scripts/build_deck.py        outline -> deck.pptx + evidence_map + layout_report
scripts/check_deck.py        independent audit -> qa.json
scripts/render_preview.py    pptx -> PDF -> PNG (or labelled mock-up)
scripts/make_result.py       result.json with every output_contract field
scripts/pptx_min.py          emergency OOXML writer (python-pptx absent)
templates/outline_template.json
reference/evidence_rules.md  locator syntax, quoting, number and attribution rules
reference/page_allocation.md page budgets for 5/10/20/45-minute talks
reference/failures.md        the seven failure modes and where each is prevented
examples/                    synthetic mini example, marked EXAMPLE ONLY
```

## 9. Maintenance

- **Version:** 1.0.0 (2026-12-09). No external services; no keys; nothing to renew.
- **Changing the look:** edit the theme constants in `scripts/pptx_min.py` (generated decks)
  or supply a template — `build_deck.py` never overrides a template's theme colours.
- **Changing the strictness:** thresholds live in `check_deck.py` (`0.6` note-word overlap,
  `1.15` time slack). Raise them only with a case in hand that justifies it.
- **Adding an input format:** add a `read_*` function in `extract_source.py` and a branch in
  `main()`; everything downstream is format-agnostic.
- **Adding a layout:** add a branch in `build_deck.py` and a name in `LAYOUT_HINTS`; the
  outline schema gains a `layout` value, nothing else changes.
