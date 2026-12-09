#!/usr/bin/env python3
"""Step 5: produce a real rendered preview of the deck.

Order of attempts:
  1. LibreOffice (`soffice`) -> PDF -> PNG per slide  (a true Office render)
  2. python-pptx + Pillow layout mock-up                 (NOT an Office render;
     it is labelled as such in preview_meta.json and in result.json)

A deck whose preview could not be produced at all is reported, never faked.

Usage
-----
    python scripts/render_preview.py --deck <deck.pptx> --out <preview_dir>
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def try_soffice(deck: Path, outdir: Path) -> Path | None:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        for cand in ("/usr/bin/soffice", "/opt/libreoffice/program/soffice",
                     r"C:\Program Files\LibreOffice\program\soffice.exe"):
            if Path(cand).exists():
                exe = cand
                break
    if not exe:
        return None
    try:
        subprocess.run([exe, "--headless", "--norestore", "--convert-to", "pdf",
                        "--outdir", str(outdir), str(deck)],
                       check=True, timeout=240,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception:
        return None
    pdf = outdir / (deck.stem + ".pdf")
    return pdf if pdf.exists() and pdf.stat().st_size > 0 else None


def pdf_to_png(pdf: Path, outdir: Path):
    import pymupdf
    doc = pymupdf.open(str(pdf))
    outs = []
    for i, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=110)
        p = outdir / f"slide_{i:02d}.png"
        pix.save(str(p))
        outs.append(str(p))
    return outs


def mockup(deck: Path, outdir: Path, dpi: int = 96):
    """Draw the shape tree with Pillow. Honest label: layout mock-up, not Office render."""
    from PIL import Image, ImageDraw, ImageFont
    from pptx import Presentation
    from pptx.util import Emu

    prs = Presentation(str(deck))
    outs = []
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except Exception:
        font = ImageFont.load_default()
    for i, slide in enumerate(prs.slides, start=1):
        W, H = int(prs.slide_width / 914400 * dpi), int(prs.slide_height / 914400 * dpi)
        img = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W - 1, H - 1], outline=(200, 200, 200))
        for sh in slide.shapes:
            try:
                l, t = sh.left / 914400 * dpi, sh.top / 914400 * dpi
                w, h = sh.width / 914400 * dpi, sh.height / 914400 * dpi
            except Exception:
                continue
            if sh.shape_type is not None and "PICTURE" in str(sh.shape_type):
                d.rectangle([l, t, l + w, t + h], outline=(120, 140, 180))
                d.line([l, t, l + w, t + h], fill=(190, 200, 220))
                d.line([l + w, t, l, t + h], fill=(190, 200, 220))
            if sh.has_text_frame and sh.text_frame.text.strip():
                d.rectangle([l, t, l + w, t + h], outline=(225, 225, 225))
                y = t + 3
                for p in sh.text_frame.paragraphs:
                    txt = "".join(r.text for r in p.runs) or p.text
                    if not txt.strip():
                        continue
                    d.text((l + 4, y), txt[:160], fill=(20, 20, 20), font=font)
                    y += 22
                    if y > t + h - 6:
                        break
        p = outdir / f"slide_{i:02d}.png"
        img.save(str(p))
        outs.append(str(p))
    return outs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    deck, outdir = Path(a.deck), Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    meta = {"deck": str(deck), "preview_kind": None, "files": [], "note": ""}

    pdf = try_soffice(deck, outdir)
    if pdf:
        try:
            meta["files"] = pdf_to_png(pdf, outdir)
            meta["preview_kind"] = "office_render_pdf"
            meta["pdf"] = str(pdf)
        except Exception as exc:
            meta["note"] = f"pdf render failed: {exc}"
    if not meta["files"]:
        try:
            meta["files"] = mockup(deck, outdir)
            meta["preview_kind"] = "layout_mockup_not_office_render"
            meta["note"] = ("LibreOffice unavailable in this environment; images are a Pillow mock-up of the "
                            "shape tree, useful for overflow/overlap inspection but NOT an Office render. "
                            "Re-open deck.pptx in PowerPoint or run soffice to obtain the true render.")
            try:
                import pymupdf
                doc = pymupdf.open()
                for png in meta["files"]:
                    doc.insert_page()
                    page = doc[-1]
                    rect = pymupdf.Rect(0, 0, 960, 540)
                    page.insert_image(rect, filename=png)
                mp = outdir / "preview_mockup.pdf"
                doc.save(str(mp))
                meta["mockup_pdf"] = str(mp)
            except Exception as exc:
                meta["note"] += f" (mock-up pdf failed: {exc})"
        except Exception as exc:
            meta["preview_kind"] = "none"
            meta["note"] = f"preview could not be produced: {exc}"
    (outdir / "preview_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PREVIEW_%s files=%d" % (meta["preview_kind"] or "none", len(meta["files"])))
    return 0 if meta["files"] else 5


if __name__ == "__main__":
    sys.exit(main())
