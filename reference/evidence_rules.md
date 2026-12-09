# Evidence rules

The page-level evidence map is the part of this skill that a reviewer can check without
trusting the author. These rules make it checkable.

## 1. What counts as evidence

| `kind` | Use for | Never use for |
|---|---|---|
| `figure` | A plot, diagram, architecture figure, photo of a setup | A figure the paper does not contain |
| `table` | A results table, an ablation table, a comparison table | A table you reconstructed from memory |
| `equation` | The formal definition of the method | A formula you "simplified" |
| `section` | A claim stated in prose (limitations, discussion, setup) | A section you did not read |
| `quote` | A verbatim sentence the page leans on | A paraphrase dressed as a quote |
| `data` | A number read off a figure (only when the paper states it in text) | A value you estimated from a chart |

**Rule of thumb:** if you cannot point at a line of `source.json`, you cannot put the claim
on a slide.

## 2. Locator syntax

Copy the paper's own label. Do not translate, do not renumber, do not "fix" the style.

| Paper writes | `locator` |
|---|---|
| `Figure 3:` / `Fig. 3` | `Figure 3` or `Fig. 3` — whichever appears in the text |
| `Table II` | `Table II` |
| `Section 4.1` / `4.1 Methods` | `Section 4.1` or `4.1 Methods` |
| `Eq. (3)` / `(3)` | `Eq. (3)` |
| Chinese paper | `图 3`, `表 2`, `第 4.1 节` — keep the original script |

The checker searches the extracted paper text for the locator (with a few spelling
variants). A locator that cannot be found is reported, not silently accepted.

## 3. Quoting

- `verbatim` is an **exact substring** of the paper, at most 25 words, cut at a sentence
  boundary when possible.
- Normalise nothing: keep `41%`, `128k`, `p < 0.05`, the units, the sign.
- If the sentence is longer than 25 words, quote the clause that carries the number and put
  the rest in `note`.
- A quote that fails the checker's substring test means the wording was reconstructed from
  memory. That is the single most common way a deck ends up misreporting a paper. Fix the
  quote, do not loosen the check.

## 4. Numbers

- Copy the value **and** its unit **and** its condition (`at 128k tokens`, `on SQuAD 1.1`,
  `n = 32`).
- Never convert units, never re-round, never compute a derived quantity on a slide
  ("2.1x faster" is allowed only if the paper prints it).
- Percentages, sample sizes, error bars and confidence intervals are part of the number.
  Dropping `± 0.3` changes the claim.
- A number that appears only in your own arithmetic is not evidence. If the paper gives
  `71.2` and `70.9`, you may show both; you may not show "0.3 points" unless the paper says
  so.

## 5. Attribution

- Baselines and prior-work numbers must be labelled as such on the slide
  (`baseline (Chen et al., 2023)`).
- A figure reproduced from another paper is not this paper's result. Mark it
  "from [ref]" in the caption.
- A schematic, architecture diagram or toy example is a **scheme**, not a result. The slide
  claim must say "scheme" / "overview", never "performance".

## 6. What the evidence map must let a reviewer do

For each slide, `evidence_map.json` records: slide id, index, role, claim, and for each
evidence entry the id, kind, locator, page, verbatim quote, and whether the locator and the
quote were found in the extracted paper text. A reviewer can therefore verify a page in
under a minute: find the locator, compare the quote, compare the slide.
