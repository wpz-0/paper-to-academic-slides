#!/usr/bin/env python3
"""Reproduce one paper->slides case end to end.

This is the entry point the bundle advertises. It runs the mechanical half of the
pipeline (extract -> build -> audit -> render -> result) for a case directory and
refuses to invent the intellectual half: if `outline.json` is missing it says so
and exits 2, because the mainline and the page claims are exactly what a human or
an agent must author.

Usage
-----
    python src/reproduce.py --case-dir /input --work /app/work --out /app/output
    python src/reproduce.py --case-dir /input --outline /app/work/outline.json \
        --work /app/work --out /app/output

Exit codes: 0 ok, 2 outline missing, 3 source unreadable, 4 build failed,
5 preview failed, 6 self-check reported issues (deck still written).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
SCRIPTS = SKILL_DIR / "scripts"


def run(script: str, *args: str) -> int:
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    print("+", " ".join(cmd[2:]))
    return subprocess.run(cmd).returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-dir", default="/input", help="directory holding case.json / paper / template")
    ap.add_argument("--case", default=None, help="explicit path to case.json (default: <case-dir>/case.json)")
    ap.add_argument("--outline", default=None, help="path to the authored outline.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--skip-preview", action="store_true")
    a = ap.parse_args()

    case_dir, work, out = Path(a.case_dir), Path(a.work), Path(a.out)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    case = Path(a.case) if a.case else case_dir / "case.json"
    outline = Path(a.outline) if a.outline else work / "outline.json"

    rc = run("extract_source.py", "--input", str(case_dir), "--out", str(work))
    if rc == 3:
        print("REPRODUCE_PARTIAL source could not be read; see", work / "source.json")
        return 3
    if rc:
        return rc

    if not outline.exists():
        print(f"REPRODUCE_NEEDS_OUTLINE {outline} does not exist.\n"
              f"Author it from templates/outline_template.json (mainline + evidence[] + slides[]), "
              f"then rerun with --outline {outline}.\n"
              f"The scripts deliberately do not invent the mainline or the page claims.")
        return 2

    rc = run("build_deck.py", "--case", str(case), "--outline", str(outline),
             "--source", str(work / "source.json"), "--out", str(work))
    if rc:
        return 4

    qa_rc = run("check_deck.py", "--outline", str(outline), "--source", str(work / "source.json"),
                "--case", str(case), "--layout", str(work / "layout_report.json"),
                "--out", str(work / "qa.json"))

    prev_rc = 0
    if not a.skip_preview:
        prev_rc = run("render_preview.py", "--deck", str(work / "deck.pptx"), "--out", str(work / "preview"))

    rc = run("make_result.py", "--case", str(case), "--work", str(work), "--out", str(out),
             "--outline", str(outline))
    if rc:
        return rc

    for name in ("deck.pptx", "evidence_map.json", "qa.json", "layout_report.json"):
        src = work / name
        if src.exists():
            (out / name).write_bytes(src.read_bytes())
    prev = work / "preview"
    if prev.is_dir():
        (out / "preview").mkdir(exist_ok=True)
        for png in prev.glob("slide_*.png"):
            (out / "preview" / png.name).write_bytes(png.read_bytes())

    result = json.loads((out / "result.json").read_text(encoding="utf-8")) if (out / "result.json").exists() else {}
    print("REPRODUCE_DONE status=%s deck=%s slides=%s" % (
        result.get("status"), out / "deck.pptx", (work / "layout_report.json").exists()
        and json.loads((work / "layout_report.json").read_text(encoding="utf-8")).get("slide_count")))
    if qa_rc:
        print("REPRODUCE_QA_NEEDS_FIX the deck was written but the self-check reported issues; "
              "fix outline.json and rerun. Details:", work / "qa.json")
        return 6
    if prev_rc:
        print("REPRODUCE_PREVIEW_FAILED no preview image was produced; see", work / "preview/preview_meta.json")
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
