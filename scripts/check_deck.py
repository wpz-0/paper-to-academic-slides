#!/usr/bin/env python3
"""Step 4: independent self-check. Nothing here edits the deck - it only reports.

Four checks that map 1:1 to the failure modes named in the task:
  numeric    every number/unit printed on a slide must appear in the paper text
  evidence   every cited locator must be findable in the paper (Fig./Table/§/p.)
  notes      speaker notes must not be a copy of the slide text
  budget     slide count and talk time must respect the case limits

Usage
-----
    python scripts/check_deck.py --outline <outline.json> --source <source.json> \
        --case <case.json> --layout <layout_report.json> --out <qa.json>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

NUM_RE = re.compile(r"(?<![\w.])([+\-−]?\d+(?:[.,]\d+)*)\s*(%|pp|ms|s|sec|seconds|GB|MB|KB|TB|Hz|kHz|MHz|GHz|"
                    r"nm|µm|um|mm|cm|m|km|K|°C|J|kJ|W|kW|Wh|eV|MeV|GeV|T|mT|V|mV|A|mA|mol|M|mM|g|kg|mg|ml|L|d|h|min|fps|x)?")
TOKEN_RE = re.compile(r"[\w%±]+")
STOP = set("the a an of to in on for and or with by from as at is are was were be been this that these those it its "
           "we our their can may not no than more less most least such which while where when if then also only "
           "的 了 是 在 和 与 及 对 为 以 等 中 其 该 此 我们 研究 结果 方法".split())


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def slide_text(spec: dict) -> str:
    bits = [spec.get("claim", "")]
    for b in spec.get("bullets", []) or []:
        bits.append(b.get("text", "") if isinstance(b, dict) else str(b))
    if spec.get("quote"):
        bits.append(spec["quote"])
    for r in (spec.get("table", {}) or {}).get("rows", []):
        bits += [str(c) for c in r]
    if spec.get("takeaway"):
        bits.append(spec["takeaway"])
    return " ".join(bits)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outline", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--case", default=None)
    ap.add_argument("--layout", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    outline = json.loads(Path(a.outline).read_text(encoding="utf-8"))
    source = json.loads(Path(a.source).read_text(encoding="utf-8"))
    case = json.loads(Path(a.case).read_text(encoding="utf-8")) if a.case and Path(a.case).exists() else {}
    layout = json.loads(Path(a.layout).read_text(encoding="utf-8")) if a.layout and Path(a.layout).exists() else {}

    src_all = " ".join(norm(p.get("text", "")) for p in source.get("pages", []))
    paper_nums = set()
    for n in source.get("numbers", []):
        paper_nums.add(n["token"].lstrip("+"))
    for m in re.finditer(r"\d+(?:\.\d+)?", src_all):
        paper_nums.add(m.group(0))

    slides = outline.get("slides", [])
    issues, stats = [], {"numbers_checked": 0, "numbers_bad": 0, "evidence": 0, "evidence_bad": 0,
                         "notes_checked": 0, "notes_repeat": 0}

    # ---------- numeric fidelity
    for i, s in enumerate(slides, start=1):
        txt = norm(slide_text(s))
        for m in NUM_RE.finditer(txt):
            raw = m.group(1).replace(",", "")
            unit = (m.group(2) or "").strip()
            tok = raw + (unit if unit else "")
            stats["numbers_checked"] += 1
            base = raw.lstrip("+-")
            if base in paper_nums or raw in paper_nums:
                continue
            alt = raw.replace(".", "")
            if alt in paper_nums:
                continue
            stats["numbers_bad"] += 1
            issues.append({"slide": s.get("id", f"s{i:02d}"), "check": "numeric_fidelity",
                           "detail": f"'{tok}' not found in paper text - verify it is not a rewritten value"})

    # ---------- evidence
    ev_index = {e["id"]: e for e in outline.get("evidence", [])}
    for s in slides:
        eids = s.get("evidence", []) or []
        if not eids:
            issues.append({"slide": s.get("id", ""), "check": "evidence",
                           "detail": "slide has no evidence pointer"})
            stats["evidence"] += 1
            stats["evidence_bad"] += 1
        for eid in eids:
            stats["evidence"] += 1
            ev = ev_index.get(eid)
            if not ev:
                stats["evidence_bad"] += 1
                issues.append({"slide": s.get("id", ""), "check": "evidence",
                               "detail": f"evidence id {eid} undefined"})
                continue
            loc = norm(ev.get("locator", ""))
            variants = [loc, loc.replace("figure", "fig."), loc.replace("fig.", "figure"),
                        loc.replace("图", "figure"), loc.replace("表", "table")]
            if loc and not any(v and v in src_all for v in variants):
                stats["evidence_bad"] += 1
                issues.append({"slide": s.get("id", ""), "check": "evidence",
                               "detail": f"locator '{ev.get('locator')}' not found in extracted paper text"})

    # ---------- notes must add information, not repeat the slide
    for s in slides:
        n = s.get("notes", {}) or {}
        note = " ".join(str(n.get(k, "")) for k in ("transition", "emphasis", "backup"))
        if not note.strip():
            stats["notes_checked"] += 1
            stats["notes_repeat"] += 1
            issues.append({"slide": s.get("id", ""), "check": "notes", "detail": "speaker notes missing"})
            continue
        stats["notes_checked"] += 1
        a_tok = {t for t in TOKEN_RE.findall(norm(slide_text(s))) if len(t) > 3 and t not in STOP}
        b_tok = {t for t in TOKEN_RE.findall(norm(note)) if len(t) > 3 and t not in STOP}
        if b_tok:
            # how much of the note is just slide vocabulary (restatement direction)
            overlap = len(a_tok & b_tok) / len(b_tok)
            if overlap > 0.6:
                stats["notes_repeat"] += 1
                issues.append({"slide": s.get("id", ""), "check": "notes",
                               "detail": f"notes repeat slide wording ({overlap:.0%} of the note's words "
                                         f"already appear on the slide); write transition/emphasis/backup instead"})
        missing_roles = [k for k in ("transition", "emphasis") if not str(n.get(k, "")).strip()]
        if missing_roles:
            stats["notes_repeat"] += 1
            issues.append({"slide": s.get("id", ""), "check": "notes",
                           "detail": "notes lack " + " and ".join(missing_roles)})

    # ---------- budget
    limit = None
    for k in ("slide_count", "max_slides", "slides", "page_limit"):
        v = _dig(case, k)
        if isinstance(v, int):
            limit = v
            break
    if limit is not None and len(slides) > limit:
        issues.append({"slide": "*", "check": "budget", "detail": f"{len(slides)} slides > limit {limit}"})
    seconds = sum(int((s.get("notes", {}) or {}).get("seconds", 0) or 0) for s in slides)
    dur = _dig(case, "duration", "time_limit", "talk_time")
    if isinstance(dur, (int, float)) and seconds and seconds > dur * 60 * 1.15:
        issues.append({"slide": "*", "check": "budget",
                       "detail": f"planned {seconds}s exceeds the {dur} min slot"})

    # ---------- layout report merge
    lay = layout.get("slides", {}) if layout else {}
    overflow = [{"slide": k, "detail": "text still overflows at minimum font size"}
                for k, v in lay.items() if isinstance(v, dict) and not v.get("all_fit", True)]

    qa = {
        "status": "pass" if not issues and not overflow else "needs_fix",
        "summary": {**stats, "issues": len(issues), "overflow_slides": len(overflow),
                    "slide_count": len(slides), "planned_seconds": seconds},
        "issues": issues,
        "overflow": overflow,
        "checks_run": ["numeric_fidelity", "evidence_locator", "notes_non_redundancy",
                       "slide_budget", "layout_fit"],
        "not_checked": ["scientific correctness of the claim itself (needs a human or the paper's own reviewer)",
                        "visual quality of the rendered deck (see preview images)"],
    }
    Path(a.out).write_text(json.dumps(qa, ensure_ascii=False, indent=1), encoding="utf-8")
    print("QA_%s numbers=%d/%d evidence=%d/%d notes_repeat=%d issues=%d" % (
        qa["status"].upper(), stats["numbers_bad"], stats["numbers_checked"],
        stats["evidence_bad"], stats["evidence"], stats["notes_repeat"], len(issues)))
    return 0 if qa["status"] == "pass" else 1


def _dig(o, *keys):
    if isinstance(o, dict):
        for k, v in o.items():
            if any(kk in k.lower() for kk in keys) and isinstance(v, (int, float)):
                return v
        for v in o.values():
            r = _dig(v, *keys)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = _dig(v, *keys)
            if r is not None:
                return r
    return None


if __name__ == "__main__":
    sys.exit(main())
