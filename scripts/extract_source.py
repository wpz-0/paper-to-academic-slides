#!/usr/bin/env python3
"""Step 1 of the paper->slides pipeline: turn the source material into a
machine-checkable `source.json` that every later step cites.

Design rule: nothing downstream may invent paper content. Everything the deck
says must be traceable to a line of this file, so this file keeps page numbers,
verbatim caption lines, detected figures/tables, and the numeric inventory of
the paper.

Usage
-----
    python scripts/extract_source.py --input <file-or-dir> --out <workdir>

Inputs accepted: .pdf, .docx, .txt, .md, or a directory (first matching file
wins). Output: <workdir>/source.json plus <workdir>/figures/*.png
Exit code 0 on success, 3 on "source unreadable" (caller must report partial).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

CAPTION_RE = re.compile(
    r"^\s*(?:(?P<kind>Figure|Fig\.?|Table|图|表|Scheme|Equation|Eq\.?)\s*"
    r"(?P<num>S?\d{1,3}|[IVXLC]{1,5}|[A-Z]{1,2}\d{1,3}))\s*[:.．、]?\s*(?P<cap>.*)$"
)
HEADING_RE = re.compile(r"^\s*(?:(?P<num>\d{1,2}(?:\.\d{1,2}){0,2})\s+)?(?P<title>[A-Z][^.]{2,70})$")
KNOWN_HEADINGS = {
    "abstract", "introduction", "background", "related work", "method", "methods",
    "methodology", "approach", "experimental setup", "experiments", "results",
    "evaluation", "discussion", "limitations", "conclusion", "conclusions",
    "acknowledgments", "acknowledgements", "references", "摘要", "引言", "绪论",
    "方法", "实验", "结果", "讨论", "结论", "参考文献",
}
NUM_RE = re.compile(r"(?<![\w.])([+\-−]?\d+(?:[.,]\d+)*(?:\s?(?:%|±\s?\d+(?:\.\d+)?))?)")
BULLETISH = re.compile(r"^\s*(?:[-*•–—·]|\d{1,2}[.)])\s+")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = s.replace("\uff0c", ",").replace("\u3002", ".")
    return s


def _numeric_inventory(pages):
    """Every numeric token in the paper, normalised, with its page."""
    inv = []
    for p in pages:
        for m in NUM_RE.finditer(_norm(p["text"])):
            tok = m.group(1).replace(" ", "")
            tok = tok.replace(",", "")
            if tok in {"", "-", "."}:
                continue
            inv.append({"token": tok, "page": p["page"]})
    # de-duplicate but keep first page of occurrence
    seen, out = set(), []
    for e in inv:
        if e["token"] not in seen:
            seen.add(e["token"])
            out.append(e)
    return out


def _looks_like_heading(line: str) -> bool:
    raw = line.strip()
    if not (3 <= len(raw) <= 78):
        return False
    if raw.endswith((".", ",", ";", ":")) and not raw.endswith("."):
        return False
    m = HEADING_RE.match(raw)
    if not m:
        return False
    title = (m.group("title") or "").strip().lower().rstrip(".")
    return bool(m.group("num")) or title in KNOWN_HEADINGS or title.split(":")[0].strip() in KNOWN_HEADINGS


def read_pdf(path: Path, workdir: Path):
    try:
        import pymupdf  # PyMuPDF
    except Exception:
        try:
            import fitz as pymupdf  # legacy import name
        except Exception as exc:  # pragma: no cover - depends on image
            raise RuntimeError(f"PyMuPDF unavailable: {exc}")

    doc = pymupdf.open(str(path))
    if doc.is_encrypted:
        # try empty password; some PDFs only declare encryption
        try:
            doc.authenticate("")
        except Exception:
            pass
    pages, figdir = [], workdir / "figures"
    figdir.mkdir(parents=True, exist_ok=True)
    figure_records = []
    empty_pages = 0
    for i, page in enumerate(doc, start=1):
        try:
            text = page.get_text("text")
        except Exception:
            text = ""
        if not text.strip():
            empty_pages += 1
        lines = [_norm(x) for x in text.splitlines()]
        caps = [ln for ln in lines if CAPTION_RE.match(ln)]
        heads = [ln.strip() for ln in lines if _looks_like_heading(ln)]
        pages.append({
            "page": i,
            "text": text,
            "chars": len(text.strip()),
            "headings": heads[:12],
            "captions": caps[:20],
        })
        # ---- figure extraction: embedded image above the caption, else page crop
        for cap in caps[:6]:
            m = CAPTION_RE.match(cap)
            if not m or m.group("kind").lower() not in {"figure", "fig", "fig.", "图"}:
                continue
            key = f"p{i:02d}_{m.group('num')}"
            try:
                rects = page.get_image_rects(page.get_images(full=True)[0][0]) if page.get_images(full=True) else []
            except Exception:
                rects = []
            placed = None
            if rects:
                # largest image on the page
                best = None
                for img in page.get_images(full=True):
                    try:
                        for r in page.get_image_rects(img[0]):
                            if best is None or r.get_area() > best.get_area():
                                best = r
                    except Exception:
                        continue
                placed = best
            try:
                if placed is not None and placed.get_area() > 2000:
                    pix = page.get_pixmap(clip=placed, dpi=200)
                    kind = "extracted_image"
                else:
                    # crop the band above the caption, capped at 45% of page height
                    rect = page.rect
                    cap_y = None
                    for blk in page.get_text("blocks"):
                        blk_text = _norm(blk[4])
                        if CAPTION_RE.match(blk_text) and m.group("num") in blk_text:
                            cap_y = blk[1]
                            break
                    top = max(rect.y0 + 30, (cap_y if cap_y else rect.y0 + rect.height * 0.5) - rect.height * 0.45)
                    clip = pymupdf.Rect(rect.x0 + 12, top, rect.x1 - 12, (cap_y if cap_y else rect.y1 - 30) - 2)
                    if clip.height < 40:
                        continue
                    pix = page.get_pixmap(clip=clip, dpi=180)
                    kind = "page_crop"
                out = figdir / f"{key}.png"
                pix.save(str(out))
                figure_records.append({
                    "id": key, "page": i, "kind": kind,
                    "locator": f"{m.group('kind')} {m.group('num')}".replace("Fig.", "Figure"),
                    "caption": m.group("cap").strip()[:300], "file": str(out),
                })
            except Exception as exc:  # never fail the whole run on one figure
                figure_records.append({"id": key, "page": i, "kind": "failed", "error": str(exc)})

    return {
        "format": "pdf",
        "pages": pages,
        "figures": figure_records,
        "stats": {"pages": len(pages), "empty_pages": empty_pages,
                  "chars": sum(p["chars"] for p in pages)},
        "warnings": (["PDF has %d page(s) with no extractable text" % empty_pages] if empty_pages else []),
    }


def read_docx(path: Path):
    import docx  # python-docx

    d = docx.Document(str(path))
    buf, tables = [], []
    for p in d.paragraphs:
        buf.append(p.text)
    for t in d.tables:
        rows = [" | ".join(c.text.strip() for c in r.cells) for r in t.rows]
        tables.append(rows)
    text = "\n".join(buf)
    pages = [{"page": 1, "text": text, "chars": len(text), "headings": [], "captions": []}]
    return {"format": "docx", "pages": pages, "figures": [],
            "tables": tables, "stats": {"pages": 1, "empty_pages": 0, "chars": len(text)},
            "warnings": ["DOCX has no stable page numbering; locators fall back to section names"]}


def read_text(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    pages = [{"page": 1, "text": text, "chars": len(text), "headings": [], "captions": []}]
    return {"format": path.suffix.lower().lstrip("."), "pages": pages, "figures": [],
            "stats": {"pages": 1, "empty_pages": 0, "chars": len(text)},
            "warnings": ["plain text input: page locators unavailable, use section names"]}


def pick_source(target: Path) -> Path:
    if target.is_file():
        return target
    order = [".pdf", ".docx", ".md", ".txt"]
    for ext in order:
        hits = sorted(target.rglob(f"*{ext}"))
        hits = [h for h in hits if "template" not in h.name.lower()]
        if hits:
            return hits[0]
    raise FileNotFoundError(f"no readable source document under {target}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--case", default=None, help="optional case.json to record case_id")
    a = ap.parse_args()

    src = Path(a.input)
    work = Path(a.out)
    work.mkdir(parents=True, exist_ok=True)

    try:
        path = pick_source(src)
    except FileNotFoundError as exc:
        (work / "source.json").write_text(json.dumps(
            {"status": "failed", "error": str(exc), "pages": [], "figures": [], "stats": {}},
            ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"EXTRACT_FAILED {exc}")
        return 3

    try:
        if path.suffix.lower() == ".pdf":
            data = read_pdf(path, work)
        elif path.suffix.lower() == ".docx":
            data = read_docx(path)
        else:
            data = read_text(path)
    except Exception as exc:
        (work / "source.json").write_text(json.dumps(
            {"status": "failed", "error": f"{type(exc).__name__}: {exc}", "pages": [], "figures": [], "stats": {}},
            ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"EXTRACT_FAILED {type(exc).__name__}: {exc}")
        return 3

    data["source_file"] = str(path)
    data["status"] = "ok"
    data["numbers"] = _numeric_inventory(data["pages"])
    if a.case:
        data["case_id"] = json.loads(Path(a.case).read_text(encoding="utf-8")).get("case_id", "")
    (work / "source.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    print("EXTRACT_OK file=%s pages=%s chars=%s figures=%s numbers=%s" % (
        path.name, data["stats"]["pages"], data["stats"]["chars"],
        len(data.get("figures", [])), len(data["numbers"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
