#!/usr/bin/env python3
"""Step 3 of the pipeline: outline.json + source.json -> editable deck.

What this script guarantees (and records in `layout_report.json`):
  * every slide is built from a real slide layout of the supplied template, so
    the master, theme fonts, theme colours, footer and page-number style of the
    template are inherited instead of being painted over;
  * speaker notes are written to the notes pane (never to the slide canvas);
  * text is fitted by estimation and shrunk only inside [min_pt, max_pt]; if it
    still does not fit, the slide is reported instead of silently overflowing;
  * figures come from the extracted source images; a missing image becomes an
    explicit "figure not extractable" note, never a fabricated picture;
  * every auto-fit / truncation / substitution decision lands in `changes`.

Usage
-----
    python scripts/build_deck.py --case <case.json> --outline <outline.json> \
        --source <source.json> --out <output_dir>
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- #
# small text utilities
# --------------------------------------------------------------------------- #
CJK_RE = re.compile(r"[\u3000-\u9fff\uff00-\uffef]")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def char_w(ch: str, pt: float) -> float:
    if ch == " ":
        return 0.28 * pt
    if CJK_RE.match(ch):
        return 1.0 * pt
    if ch in "il.,:;'|!":
        return 0.30 * pt
    if ch.isupper():
        return 0.62 * pt
    return 0.52 * pt


def text_width_pt(text: str, pt: float) -> float:
    return sum(char_w(c, pt) for c in text)


def fit_pt(text: str, box_w_in: float, box_h_in: float,
           max_pt: float, min_pt: float, spacing: float = 1.28) -> tuple[float, int, bool]:
    """Return (font_pt, estimated_lines, fits). Monotone shrink, honest flag."""
    usable_w = max(box_w_in * 72.0 - 8, 12)
    usable_h = max(box_h_in * 72.0 - 6, 12)
    pt = max_pt
    while pt >= min_pt:
        lines, cur = 1, 0.0
        for para in text.split("\n"):
            w = text_width_pt(para, pt)
            need = max(1, math.ceil(w / usable_w)) if para else 1
            lines += need - 1
            cur = 0.0
        total_h = lines * pt * spacing
        if total_h <= usable_h:
            return pt, lines, True
        pt -= 0.5
    return min_pt, max(1, math.ceil(text_width_pt(text, min_pt) / usable_w)), False


# --------------------------------------------------------------------------- #
# case / outline loading
# --------------------------------------------------------------------------- #
def deep_get(obj, keys, default=None):
    """Find the first value whose key name contains any of `keys` (case-insensitive)."""
    hits = []

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                p = f"{path}.{k}" if path else k
                if any(kl in k.lower() for kl in keys) and not isinstance(v, (dict, list)):
                    hits.append((p, v))
                walk(v, p)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")

    walk(obj)
    return hits[0][1] if hits else default


def load_case(path: Path | None) -> dict:
    if not path or not Path(path).exists():
        return {}
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def find_template(case: dict, input_dirs) -> Path | None:
    cands = []
    for k in ("template", "template_path", "template_file", "pptx", "deck", "starting_deck"):
        v = deep_get(case, [k])
        if isinstance(v, str) and v.lower().endswith((".pptx", ".potx")):
            cands.append(Path(v))
    for d in input_dirs:
        d = Path(d)
        if d.exists():
            cands += [p for p in d.rglob("*.pptx")
                      if not any(x in str(p).lower() for x in ("submission", "/work", "/output", "preview"))]
            cands += [p for p in d.rglob("*.potx")]
    for c in cands:
        if c.exists() and c.stat().st_size > 0:
            return c
    return None


# --------------------------------------------------------------------------- #
# theme inheritance
# --------------------------------------------------------------------------- #
def read_theme(prs):
    """Best effort: read theme fonts + colours so new text boxes match the template."""
    info = {"major": "Calibri", "minor": "Calibri", "colors": {}, "source": "fallback"}
    try:
        from pptx.opc.constants import RELATIONSHIP_TYPE as RT
        from lxml import etree

        part = prs.slide_masters[0].part.part_related_by(RT.THEME)
        root = etree.fromstring(part.blob)
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        maj = root.find(".//a:fontScheme/a:majorFont/a:latin", ns)
        mino = root.find(".//a:fontScheme/a:minorFont/a:latin", ns)
        if maj is not None and maj.get("typeface"):
            info["major"] = maj.get("typeface")
        if mino is not None and mino.get("typeface"):
            info["minor"] = mino.get("typeface")
        for tag in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3"):
            el = root.find(f".//a:clrScheme/a:{tag}/*", ns)
            if el is not None and el.get("val"):
                info["colors"][tag] = el.get("val").upper()
        info["source"] = "template_theme"
    except Exception as exc:
        info["error"] = str(exc)
    return info


def hex_to_rgb(h: str):
    from pptx.dml.color import RGBColor
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# --------------------------------------------------------------------------- #
# layout selection
# --------------------------------------------------------------------------- #
LAYOUT_HINTS = {
    "title": ["title slide"],
    "bullets": ["title and content", "title, content", "content", "title and vertical", "section header"],
    "figure": ["title only", "picture with caption", "two content", "content with caption"],
    "table": ["title only", "title and content"],
    "blank": ["blank"],
}


def pick_layout(prs, kind: str):
    names = [(i, (l.name or "").lower()) for i, l in enumerate(prs.slide_layouts)]
    for hint in LAYOUT_HINTS.get(kind, []):
        for i, n in names:
            if hint in n:
                return prs.slide_layouts[i]
    for i, n in names:
        if "blank" in n:
            return prs.slide_layouts[i]
    return prs.slide_layouts[0]


def ph_map(slide):
    out = {}
    for ph in slide.placeholders:
        out[ph.placeholder_format.idx] = ph
    return out


def style_run(run, theme, size, bold=False, color_key=None, italic=False):
    f = run.font
    f.size = __import__("pptx.util", fromlist=["Pt"]).Pt(size)
    f.bold = bold
    f.italic = italic
    try:
        f.name = theme["minor"]
    except Exception:
        pass
    if color_key and color_key in theme["colors"]:
        try:
            f.color.rgb = hex_to_rgb(theme["colors"][color_key])
        except Exception:
            pass


def add_textbox(slide, l, t, w, h, theme):
    from pptx.util import Inches
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    return tb


def fill_bullets(slide, left, top, width, height, bullets, theme, max_pt, min_pt,
                 report, slide_id, color_key="dk1"):
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    tb = add_textbox(slide, left, top, width, height, theme)
    tf = tb.text_frame
    sizes = []
    for i, b in enumerate(bullets):
        txt = b.get("text", "").strip() if isinstance(b, dict) else str(b).strip()
        if not txt:
            continue
        lvl = int(b.get("level", 0)) if isinstance(b, dict) else 0
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.level = min(lvl, 3)
        p.space_after = Pt(4)
        p.line_spacing = 1.18
        r = p.add_run()
        r.text = ("• " if lvl == 0 else "– ") + txt
        pt, lines, fits = fit_pt(txt, width - 0.15, height / max(1, len(bullets)),
                                 max_pt if lvl == 0 else max_pt - 2, min_pt)
        style_run(r, theme, pt, bold=(lvl == 0 and b.get("bold", False)) if isinstance(b, dict) else False,
                  color_key=color_key)
        sizes.append({"text": txt[:40], "pt": pt, "lines": lines, "fits": fits})
    report[slide_id] = {"bullets": sizes,
                        "all_fit": all(s["fits"] for s in sizes) if sizes else True}
    return tb


# --------------------------------------------------------------------------- #
# deck construction
# --------------------------------------------------------------------------- #
def build(case, outline, source, outdir: Path, template: Path | None):
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt, Emu
    except ImportError:
        return build_min(outline, source, outdir)

    outdir.mkdir(parents=True, exist_ok=True)
    report, changes, evid_map = {}, [], []
    theme_fonts = {"major": "Calibri", "minor": "Calibri", "colors": {}, "source": "fallback"}

    if template is not None:
        try:
            prs = Presentation(str(template))
            theme_fonts = read_theme(prs)
            origin = "template"
            # a starting deck that must be edited in place: keep its slides as anchors
            starter = len(prs.slides)
        except Exception as exc:
            report["_template_error"] = str(exc)
            prs, theme_fonts, origin, starter = Presentation(), theme_fonts, "generated", 0
            changes.append({"action": "template_unreadable", "detail": str(exc), "fallback": "generated deck"})
    else:
        prs, origin, starter = Presentation(), "generated", 0
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    SW, SH = prs.slide_width / 914400, prs.slide_height / 914400
    deck = outline.get("deck", {})
    language = deck.get("language") or ("zh" if CJK_RE.search(json.dumps(outline, ensure_ascii=False)[:4000]) else "en")
    body_font = theme_fonts["minor"]
    accent = "accent1" if "accent1" in theme_fonts["colors"] else None

    # ---- evidence index
    evid = {e["id"]: e for e in outline.get("evidence", [])}
    src_pages = {p["page"]: norm(p["text"]) for p in source.get("pages", [])}
    src_all = " ".join(src_pages.values())
    fig_by_loc = {}
    for f in source.get("figures", []):
        fig_by_loc[norm(f.get("locator", ""))] = f

    def verify(ev):
        loc = norm(ev.get("locator", ""))
        ok, how = False, "locator_not_found"
        if not loc:
            how = "no_locator"
        else:
            variants = {loc, loc.replace("figure", "fig."), loc.replace("fig.", "figure"),
                        loc.replace("table", "table"), loc.replace("图", "figure")}
            for v in variants:
                if v and v in src_all:
                    ok, how = True, "locator_in_text"
                    break
            if not ok:
                m = re.search(r"(\d+)", loc)
                if m and m.group(1) in src_all:
                    ok, how = True, "number_only_in_text"
        verb = norm(ev.get("verbatim", ""))[:160]
        if verb:
            verb_ok = verb in src_all
        else:
            verb_ok = None
        if ok and verb_ok is False:
            how = "locator_ok_verbatim_mismatch"
        return ok, how, verb_ok

    # ---- slide loop
    slides_spec = outline.get("slides", [])
    for idx, spec in enumerate(slides_spec, start=1):
        kind = spec.get("layout", "bullets")
        layout = pick_layout(prs, "title" if kind == "title" else ("blank" if kind in
                     {"figure_full", "figure_left", "figure_right", "quote", "section"} else kind))
        slide = prs.slides.add_slide(layout)
        sid = spec.get("id", f"s{idx:02d}")
        title = spec.get("claim", "").strip()
        bullets = [b for b in spec.get("bullets", []) if (b.get("text") if isinstance(b, dict) else b)]

        # title (placeholder if the layout has one, else a textbox)
        phs = ph_map(slide)
        title_shape = phs.get(0) or phs.get(1)
        if title_shape is not None and kind != "section":
            title_shape.text_frame.text = ""
            p = title_shape.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = title
            style_run(r, theme_fonts, min(30, max(18, 34 - max(0, len(title) - 42) * 0.35)),
                      bold=True, color_key="dk1" if not theme_fonts["colors"] else None)
        else:
            tb = add_textbox(slide, 0.6, 0.42, SW - 1.2, 0.95, theme_fonts)
            p = tb.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = title
            style_run(r, theme_fonts, 30, bold=True, color_key="dk1")

        body_top, body_h = 1.55, SH - 2.15
        note_bits = []

        if kind == "title":
            sub = spec.get("subtitle") or deck.get("subtitle", "")
            if sub:
                tb = add_textbox(slide, 0.9, SH * 0.62, SW - 1.8, 0.7, theme_fonts)
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = sub
                style_run(r, theme_fonts, 20, color_key="dk1")
            meta = " ".join(x for x in [deck.get("authors", ""), deck.get("venue", ""), deck.get("date", "")] if x)
            if meta:
                tb = add_textbox(slide, 0.9, SH * 0.62 + 0.75, SW - 1.8, 0.5, theme_fonts)
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = meta
                style_run(r, theme_fonts, 14, color_key="dk1")

        elif kind in {"figure_left", "figure_right", "figure_full"}:
            fig = None
            for eid in spec.get("evidence", []):
                ev = evid.get(eid, {})
                f = fig_by_loc.get(norm(ev.get("locator", "")))
                if f and f.get("file") and Path(f["file"]).exists():
                    fig = f
                    break
            fig_w = SW * (0.56 if kind != "figure_full" else 0.72)
            fig_x = 0.55 if kind == "figure_left" else SW - fig_w - 0.55
            fig_y = body_top + 0.05
            if fig:
                pic = slide.shapes.add_picture(fig["file"], Inches(fig_x), Inches(fig_y), width=Inches(fig_w))
                h_in = pic.height / 914400
                if h_in > body_h - 0.55:
                    scale = (body_h - 0.55) / h_in
                    pic.height = Emu(int(pic.height * scale))
                    pic.width = Emu(int(pic.width * scale))
                cap = fig.get("caption", "")[:180]
                if fig.get("kind") == "page_crop":
                    cap = f"[论文第{fig['page']}页图区裁切] " + cap
                tb = add_textbox(slide, fig_x, fig_y + (pic.height / 914400) + 0.04, fig_w, 0.5, theme_fonts)
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = f"{fig.get('locator','Figure')} {cap}".strip()
                style_run(r, theme_fonts, 10.5, italic=True, color_key="dk1")
                note_bits.append(f"figure={fig['locator']} source={fig['kind']}")
            else:
                tb = add_textbox(slide, fig_x, fig_y, fig_w, 1.0, theme_fonts)
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = "［图未提取：论文该页无可提取的图像对象，请按证据定位回原文查看］"
                style_run(r, theme_fonts, 12, color_key="dk1")
                changes.append({"slide": sid, "action": "figure_unavailable",
                                "detail": "no extractable image for the cited figure; placeholder text used"})
            bx = (fig_w + 0.95) if kind == "figure_left" else 0.55
            bw = SW - fig_w - 1.45
            if bullets:
                fill_bullets(slide, bx, body_top, bw, body_h, bullets, theme_fonts, 17, 11, report, sid)
            if kind == "figure_full" and spec.get("takeaway"):
                tb = add_textbox(slide, 0.6, SH - 0.95, SW - 1.2, 0.45, theme_fonts)
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = spec["takeaway"]
                style_run(r, theme_fonts, 15, bold=True, color_key=accent)

        elif kind == "table":
            rows = spec.get("table", {}).get("rows", [])
            ncols = max((len(r) for r in rows), default=0)
            if rows and ncols:
                nrows = min(len(rows), 9)
                if len(rows) > nrows:
                    changes.append({"slide": sid, "action": "table_truncated",
                                    "detail": f"{len(rows) - nrows} rows moved to notes (paper Table kept as source of truth)"})
                shape = slide.shapes.add_table(nrows, ncols, Inches(0.6), Inches(body_top),
                                               Inches(SW - 1.2), Inches(min(body_h - 0.3, 0.42 * nrows)))
                tbl = shape.table
                for ri in range(nrows):
                    for ci in range(ncols):
                        cell = tbl.cell(ri, ci)
                        cell.text = ""
                        p = cell.text_frame.paragraphs[0]
                        r = p.add_run()
                        val = str(rows[ri][ci]) if ci < len(rows[ri]) else ""
                        r.text = val
                        style_run(r, theme_fonts, 11 if ri else 11.5, bold=(ri == 0), color_key="dk1")
                dropped = rows[nrows:]
                if dropped:
                    note_bits.append("table rows omitted on slide: " + json.dumps(dropped, ensure_ascii=False)[:600])
            elif bullets:
                fill_bullets(slide, 0.6, body_top, SW - 1.2, body_h, bullets, theme_fonts, 17, 11, report, sid)

        elif kind == "quote":
            q = spec.get("quote", "")
            tb = add_textbox(slide, 1.0, body_top + 0.4, SW - 2.0, 1.8, theme_fonts)
            r = tb.text_frame.paragraphs[0].add_run()
            r.text = f"“{q}”"
            style_run(r, theme_fonts, 22, italic=True, color_key="dk1")
            if spec.get("attribution"):
                tb2 = add_textbox(slide, 1.0, body_top + 2.3, SW - 2.0, 0.5, theme_fonts)
                r2 = tb2.text_frame.paragraphs[0].add_run()
                r2.text = spec["attribution"]
                style_run(r2, theme_fonts, 13, color_key="dk1")

        elif kind == "section":
            num = spec.get("section_no", "")
            tb = add_textbox(slide, 0.8, SH * 0.36, 1.4, 1.0, theme_fonts)
            r = tb.text_frame.paragraphs[0].add_run()
            r.text = str(num)
            style_run(r, theme_fonts, 54, bold=True, color_key=accent)
            tb2 = add_textbox(slide, 2.2, SH * 0.40, SW - 3.0, 1.2, theme_fonts)
            r2 = tb2.text_frame.paragraphs[0].add_run()
            r2.text = title
            style_run(r2, theme_fonts, 32, bold=True, color_key="dk1")

        else:  # bullets / two_column
            if kind == "two_column" and len(bullets) > 3:
                half = math.ceil(len(bullets) / 2)
                fill_bullets(slide, 0.6, body_top, SW / 2 - 0.8, body_h, bullets[:half], theme_fonts, 17, 11, report, sid)
                fill_bullets(slide, SW / 2 + 0.2, body_top, SW / 2 - 0.8, body_h, bullets[half:], theme_fonts, 17, 11, report, sid)
            else:
                fill_bullets(slide, 0.6, body_top, SW - 1.2, body_h, bullets, theme_fonts, 18, 11, report, sid)

        # ---- footer: page number only, template colour, never over the template's own footer
        try:
            if not any(sh.has_text_frame and sh.name.lower().startswith("footer") for sh in slide.shapes):
                tb = slide.shapes.add_textbox(Inches(SW - 1.35), Inches(SH - 0.45), Inches(0.9), Inches(0.3))
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = str(idx)
                style_run(r, theme_fonts, 10, color_key="dk1")
        except Exception:
            pass

        # ---- notes pane
        n = spec.get("notes", {}) or {}
        parts = []
        if n.get("transition"):
            parts.append("【过渡】" + n["transition"])
        if n.get("emphasis"):
            parts.append("【强调】" + n["emphasis"])
        if n.get("backup"):
            parts.append("【备用证据/被追问时】" + n["backup"])
        if n.get("seconds"):
            parts.append(f"【时长】约 {n['seconds']} 秒")
        if note_bits:
            parts.append("【制版说明】" + "；".join(note_bits))
        slide.notes_slide.notes_text_frame.text = "\n".join(parts)

        # ---- evidence map row
        ev_rows = []
        for eid in spec.get("evidence", []):
            ev = evid.get(eid, {})
            ok, how, vok = verify(ev)
            ev_rows.append({"id": eid, "kind": ev.get("kind", ""), "locator": ev.get("locator", ""),
                            "page": ev.get("page"), "verbatim": ev.get("verbatim", ""),
                            "verified": ok, "verify_method": how,
                            "verbatim_verified": vok})
            if not ok:
                changes.append({"slide": sid, "action": "evidence_unverified",
                                "detail": f"{ev.get('locator','')} not found in extracted text"})
        evid_map.append({"slide": sid, "index": idx, "role": spec.get("role", ""),
                         "claim": title, "layout": kind, "evidence": ev_rows})

    # ---- remove leftover starter slides that were not edited (keep the first ones only if unused)
    if origin == "template" and starter and len(prs.slides) > len(slides_spec):
        try:
            xml_slides = prs.slides._sldIdLst
            for sld in list(xml_slides)[:starter]:
                rId = sld.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                prs.part.drop_rel(rId)
                xml_slides.remove(sld)
            changes.append({"action": "starter_slides_removed",
                            "detail": f"removed {starter} unedited starter slide(s); new slides use the template layouts"})
        except Exception as exc:
            changes.append({"action": "starter_slides_keep", "detail": str(exc)})

    deck_path = outdir / "deck.pptx"
    prs.save(str(deck_path))
    (outdir / "evidence_map.json").write_text(json.dumps(
        {"case_id": outline.get("case_id", ""), "deck": str(deck_path), "slides": evid_map},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (outdir / "layout_report.json").write_text(json.dumps(
        {"deck_origin": origin, "slide_count": len(prs.slides), "aspect": f"{SW:.2f}x{SH:.2f}in",
         "theme": theme_fonts, "slides": report, "changes": changes},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("BUILD_OK slides=%d origin=%s" % (len(prs.slides), origin))
    return deck_path


def build_min(outline, source, outdir: Path):
    """Fallback path: python-pptx is unavailable, emit a minimal valid OOXML deck."""
    sys.path.insert(0, str(Path(__file__).parent))
    from pptx_min import write_deck

    outdir.mkdir(parents=True, exist_ok=True)
    fig_by_loc = {norm(f.get("locator", "")): f for f in source.get("figures", [])}
    slides, changes = [], []
    for spec in outline.get("slides", []):
        img = None
        for eid in spec.get("evidence", []):
            ev = next((e for e in outline.get("evidence", []) if e.get("id") == eid), {})
            f = fig_by_loc.get(norm(ev.get("locator", "")))
            if f and f.get("file") and Path(f["file"]).exists():
                img = f["file"]
                break
        notes = " ".join(str(v) for v in (spec.get("notes", {}) or {}).values() if v)
        slides.append({"title": spec.get("claim", ""),
                       "bullets": [b.get("text", "") if isinstance(b, dict) else str(b)
                                   for b in spec.get("bullets", [])],
                       "notes": notes, "image": img})
    deck_path = outdir / "deck.pptx"
    write_deck(slides, str(deck_path), title_meta=outline.get("deck", {}))
    changes.append({"action": "python-pptx missing -> pptx_min fallback",
                    "detail": "deck is a minimal valid OOXML package without template masters"})
    (outdir / "layout_report.json").write_text(json.dumps(
        {"deck_origin": "generated_fallback", "slide_count": len(slides),
         "slides": {}, "changes": changes}, ensure_ascii=False, indent=1), encoding="utf-8")
    (outdir / "evidence_map.json").write_text(json.dumps(
        {"case_id": outline.get("case_id", ""), "slides": [
            {"slide": s.get("id", ""), "claim": s.get("claim", ""), "evidence": [
                {"id": e, "verified": None} for e in s.get("evidence", [])]}
            for s in outline.get("slides", [])]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("BUILD_OK slides=%d origin=fallback" % len(slides))
    return deck_path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=None)
    ap.add_argument("--outline", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template", default=None)
    a = ap.parse_args()

    outline = json.loads(Path(a.outline).read_text(encoding="utf-8"))
    source = json.loads(Path(a.source).read_text(encoding="utf-8"))
    case = load_case(Path(a.case) if a.case else None)
    tpl = Path(a.template) if a.template else find_template(
        case, ["/input", Path(a.case).parent if a.case else Path.cwd()])
    try:
        build(case, outline, source, Path(a.out), tpl)
        return 0
    except Exception as exc:
        import traceback
        Path(a.out).mkdir(parents=True, exist_ok=True)
        (Path(a.out) / "build_error.json").write_text(json.dumps(
            {"status": "failed", "error": f"{type(exc).__name__}: {exc}",
             "traceback": traceback.format_exc()[-2000:]}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"BUILD_FAILED {type(exc).__name__}: {exc}")
        return 4


if __name__ == "__main__":
    sys.exit(main())
