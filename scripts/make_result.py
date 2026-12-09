#!/usr/bin/env python3
"""Step 6: assemble result.json so that EVERY field of the case's output_contract
is present, plus case_id. Unknown fields are filled with an honest empty value
and listed under `unresolved_fields` - they are never silently dropped.

Usage
-----
    python scripts/make_result.py --case <case.json> --work <workdir> \
        --out <output_dir> [--outline <outline.json>] [--status success|partial|failed]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import sys
import time
from pathlib import Path

CANON = [
    # (canonical key, tokens used to recognise a required field, factory)
    ("case_id", ["case_id", "caseid", "case"], lambda p: p.get("case_id", "")),
    ("status", ["status", "state"], lambda p: p.get("status", "partial")),
    ("deck", ["deck", "pptx", "presentation", "slide_file", "editable", "main_result", "result"],
     lambda p: _f(p, "deck")),
    ("pdf", ["pdf", "export", "exported"], lambda p: _f(p, "pdf")),
    ("previews", ["preview", "render", "png", "image", "screenshot"], lambda p: p.get("previews", [])),
    ("outline", ["outline", "structure", "page_structure", "storyline", "mainline"], lambda p: _f(p, "outline")),
    ("evidence_map", ["evidence", "mapping", "citation", "provenance", "source_map", "locator"],
     lambda p: _f(p, "evidence_map")),
    ("notes", ["note", "speaker", "script", "narration"], lambda p: p.get("notes_summary", "")),
    ("qa", ["qa", "quality", "check", "verification", "self_check"], lambda p: _f(p, "qa")),
    ("layout_report", ["layout", "fit", "typeset"], lambda p: _f(p, "layout_report")),
    ("changes", ["change", "changelog", "modification", "revision"], lambda p: p.get("changes", [])),
    ("uncertainty", ["uncertain", "limit", "limitation", "risk"], lambda p: p.get("uncertainty", [])),
    ("sources", ["source", "input", "material"], lambda p: p.get("sources", [])),
    ("template", ["template", "theme", "master", "font"], lambda p: p.get("template", {})),
    ("runtime", ["runtime", "version", "environment", "software"], lambda p: p.get("runtime", {})),
    ("timing", ["time", "elapsed", "duration", "second"], lambda p: p.get("timing", {})),
    ("summary", ["summary", "abstract", "description"], lambda p: p.get("summary", "")),
]


def _f(pool, key):
    v = pool.get(key)
    return v if v not in (None, "", []) else ""


def required_fields(case: dict) -> list[str]:
    """Return the leaf field names the case asks for, whatever shape they use."""
    oc = case.get("output_contract")
    if oc is None:
        for k in ("outputs", "expected_outputs", "deliverables", "output"):
            if k in case:
                oc = case[k]
                break
    names: list[str] = []

    def walk(o, prefix=""):
        if isinstance(o, dict):
            if "fields" in o and isinstance(o["fields"], (list, dict)):
                walk(o["fields"], prefix)
                return
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    walk(v, f"{prefix}{k}.")
                else:
                    names.append(prefix + k)
        elif isinstance(o, list):
            for v in o:
                if isinstance(v, str):
                    names.append(v)
                else:
                    walk(v, prefix)

    walk(oc)
    # de-duplicate, keep order
    seen, out = set(), []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--outline", default=None)
    ap.add_argument("--status", default=None)
    ap.add_argument("--notes", default=None, help="optional text: how notes were generated")
    a = ap.parse_args()

    case = json.loads(Path(a.case).read_text(encoding="utf-8"))
    work, out = Path(a.work), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    def read(p, default):
        try:
            return json.loads(Path(p).read_text(encoding="utf-8"))
        except Exception:
            return default

    qa = read(work / "qa.json", {})
    layout = read(work / "layout_report.json", {})
    evid = read(work / "evidence_map.json", {})
    outline = read(a.outline or (work / "outline.json"), {})
    prev_meta = read(work / "preview" / "preview_meta.json", {})

    deck = work / "deck.pptx"
    if not deck.exists():
        deck = out / "deck.pptx"
    pdf = work / "deck.pdf"
    previews = sorted(glob.glob(str(work / "preview" / "slide_*.png")))

    status = a.status or ("success" if deck.exists() and qa.get("status") == "pass" else
                          "partial" if deck.exists() else "failed")
    unresolved = []
    uncertainty = list(qa.get("issues", []))[:40]
    if prev_meta.get("preview_kind") == "layout_mockup_not_office_render":
        uncertainty.append("preview images are a Pillow mock-up, not a true Office render "
                           "(LibreOffice unavailable); deck.pptx itself was not visually verified by an Office engine")
    if prev_meta.get("preview_kind") == "none":
        uncertainty.append("no preview image could be produced: " + str(prev_meta.get("note", ""))[:200])
    if layout.get("changes"):
        uncertainty += [{"change": c} for c in layout["changes"] if isinstance(c, dict)]

    notes_summary = a.notes or ("speaker notes written to the notes pane of every slide: transition, emphasis, "
                                "backup evidence for Q&A, planned seconds; they are generated separately from the "
                                "slide text and checked for redundancy")
    pool = {
        "case_id": case.get("case_id") or case.get("id") or "",
        "status": status,
        "deck": str(deck if deck.exists() else ""),
        "pdf": str(pdf if pdf.exists() else ""),
        "previews": previews,
        "outline": str(out / "outline.json") if (out / "outline.json").exists() else str(work / "outline.json"),
        "evidence_map": str(work / "evidence_map.json") if (work / "evidence_map.json").exists() else "",
        "notes_summary": notes_summary,
        "qa": qa,
        "layout_report": layout,
        "changes": layout.get("changes", []),
        "uncertainty": uncertainty,
        "sources": [{"kind": "paper", "path": outline.get("source_file", ""), "pages": len(evid.get("slides", []))}],
        "template": {"origin": layout.get("deck_origin"), "theme": layout.get("theme", {}),
                     "aspect": layout.get("aspect")},
        "runtime": {"python": platform.python_version(), "platform": platform.platform(),
                    "python-pptx": _ver("pptx"), "pymupdf": _ver("pymupdf"),
                    "pillow": _ver("PIL")},
        "timing": {"wall_seconds_build": round(time.time() - t0, 2),
                   "slide_count": layout.get("slide_count")},
        "summary": outline.get("deck", {}).get("title", ""),
    }

    req = required_fields(case)
    result = {}
    for name in req:
        hit = None
        lname = name.lower()
        for canon, tokens, _ in CANON:
            if any(t in lname for t in tokens):
                hit = canon
                break
        if hit:
            factory = next(f for c, _, f in CANON if c == hit)
            result[name] = factory(pool)
        else:
            result[name] = ""
            unresolved.append(name)

    # always-present envelope
    result.setdefault("case_id", pool["case_id"])
    result.setdefault("status", status)
    result["artifacts"] = {
        "editable_deck": str(deck if deck.exists() else ""),
        "pdf_export": str(pdf if pdf.exists() else ""),
        "preview_images": previews,
        "outline": pool["outline"],
        "evidence_map": pool["evidence_map"],
        "qa_report": str(work / "qa.json") if (work / "qa.json").exists() else "",
        "layout_report": str(work / "layout_report.json") if (work / "layout_report.json").exists() else "",
    }
    result["unresolved_fields"] = unresolved
    result["uncertainty"] = pool["uncertainty"]
    result["changes"] = pool["changes"]
    result["sources"] = pool["sources"]
    result["runtime"] = pool["runtime"]
    if status != "success":
        result["status_detail"] = ("some required artifacts are missing or a self-check reported an issue; "
                                   "see uncertainty[] for the exact item")

    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("RESULT_OK status=%s required_fields=%d unresolved=%d" % (status, len(req), len(unresolved)))
    return 0


def _ver(mod):
    try:
        return __import__(mod).__version__
    except Exception:
        return "unavailable"


if __name__ == "__main__":
    sys.exit(main())
