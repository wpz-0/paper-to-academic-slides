# The seven failure modes this skill is built to avoid

Each row is a way paper→PPT conversion breaks in real research practice, the mechanism
inside this skill that prevents it, and where a reviewer can see the evidence.

| # | Failure | How it happens | What this skill does | Where it is visible |
|---|---|---|---|---|
| 1 | **Mainline lost** — the deck follows the paper's section order and reads like a table of contents | The author summarises section by section | `mainline` (problem / gap / approach / key evidence / conclusion) must be written before any slide; page order is argument order; Related Work is capped at one page | `outline.json → mainline`, `evidence_map.json → role` |
| 2 | **Citation drift** — slide 3 cites "Fig. 5" but the paper's Fig. 5 is a different experiment | Figures are renumbered by memory | Every slide carries `evidence` ids; `check_deck.py` verifies each locator against the extracted paper text and fails the run if it is missing | `qa.json → issues[check=evidence]`, `evidence_map.json → verified` |
| 3 | **Number rewriting** — 41% becomes "about 40%", 128k becomes "long", units vanish | Values retyped from memory | Numbers are copy-pasted with unit and condition; `check_deck.py` re-derives every number on a slide against the paper's numeric inventory | `qa.json → issues[check=numeric_fidelity]` |
| 4 | **Schematic sold as data** — an architecture diagram is presented as a performance result | Any figure looks like evidence | `kind` is recorded per evidence entry; a diagram page must say "scheme"/"overview" in its claim; the slide claim is an assertion about what the figure shows | `evidence_map.json → kind`, slide claim |
| 5 | **Overflow** — long sentences shrink to 8pt or run off the page | Text is pasted, then auto-fit shrinks it | Text is fitted by estimation inside `[min_pt, max_pt]`; if it still does not fit, the page is reported (`all_fit: false`) instead of silently squeezed | `layout_report.json → slides[*].all_fit`, `changes[]` |
| 6 | **Template overwritten** — the deck looks nothing like the lab's template | A new deck is built from scratch | The case's template is opened, its layouts are reused, theme fonts and colours are read from the theme part, unedited starter slides are dropped, and the page-number footer is only added when the template has none | `layout_report.json → deck_origin, theme` |
| 7 | **Notes that repeat the slide** | Notes are generated from the slide text | Notes are authored as three separate fields (transition / emphasis / backup) and checked for token overlap with the slide text | `qa.json → issues[check=notes]` |

## Two more that decide whether the deck survives contact with a reviewer

| Failure | What this skill does |
|---|---|
| **Missing or unopenable export** | `render_preview.py` converts through LibreOffice when available; if not, it produces a clearly labelled Pillow mock-up and `result.json.uncertainty` states that the preview is not an Office render |
| **Silent partial result** | `make_result.py` writes `status: success / partial / failed`, lists every `output_contract` field it could not fill in `unresolved_fields`, and copies the checker's issues into `uncertainty` |

## What this skill deliberately does not do

- It does not judge whether the paper's science is correct. The checker validates
  *fidelity to the paper*, not truth.
- It does not design figures. Extracted images are used as-is; a missing image is reported.
- It does not write the paper's prose better. It restructures for the spoken argument.
- It does not invent missing data. An unextractable figure stays a labelled gap.
