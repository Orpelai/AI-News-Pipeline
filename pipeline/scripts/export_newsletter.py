#!/usr/bin/env python3
"""
AI News Pipeline — export_newsletter.py
========================================
מאחד את שני קבצי הטיוטה החודשיים לקובץ Word מעוצב:
  1. T-tools/output/draft_mm-yyyy.md        ← חדשות מ-RSS
  2. T-tools/output/Telegram_AI_News_mm-yyyy.md  ← חדשות מטלגרם
  ↓
  O-output/Newsletter_mm-yyyy.docx

עיצוב:
  גופן: Tahoma 12
  כותרות: מודגש, #C00000
  טקסט: #3D3081
  יישור: RTL

שימוש:
  python export_newsletter.py              # החודש הנוכחי
  python export_newsletter.py --month 03 --year 2026
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path("C:/Claude_Code_Projects/Brain_Workshop/AI_News")
OUTPUT_DIR = BASE_DIR / "the-system-v8" / "T-tools" / "output"
DOCX_DIR   = BASE_DIR / "the-system-v8" / "O-output"

# ─── Colors ───────────────────────────────────────────────────────────────────
COLOR_HEADING = "C00000"   # אדום כהה
COLOR_TEXT    = "3D3081"   # סגול כהה
FONT_NAME     = "Tahoma"
FONT_SIZE     = 12


# ─── DOCX helpers ─────────────────────────────────────────────────────────────
def hex_to_rgb(hex_color: str):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def add_heading(doc, text: str, level: int = 1):
    """מוסיף כותרת מודגשת בצבע #C00000, RTL."""
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    # RTL בפסקה
    pPr = para._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    pPr.append(bidi)

    run = para.add_run(text)
    run.bold = True
    run.font.name = FONT_NAME
    run.font.size = Pt(FONT_SIZE + (4 - level * 2))  # H1=16, H2=14, H3=12
    run.font.color.rgb = RGBColor(*hex_to_rgb(COLOR_HEADING))

    # RTL ב-run
    rPr = run._r.get_or_add_rPr()
    rtl_el = OxmlElement("w:rtl")
    rPr.append(rtl_el)

    return para


def add_body_paragraph(doc, text: str, bold_parts=None):
    """מוסיף פסקת גוף בצבע #3D3081, RTL."""
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    if not text.strip():
        doc.add_paragraph()
        return

    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    pPr = para._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    pPr.append(bidi)

    run = para.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = Pt(FONT_SIZE)
    run.font.color.rgb = RGBColor(*hex_to_rgb(COLOR_TEXT))

    rPr = run._r.get_or_add_rPr()
    rtl_el = OxmlElement("w:rtl")
    rPr.append(rtl_el)

    return para


def add_separator(doc):
    """מוסיף קו הפרדה."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    para = doc.add_paragraph()
    pPr = para._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "C00000")
    pBdr.append(bottom)
    pPr.append(pBdr)


# ─── Markdown Parser ──────────────────────────────────────────────────────────
def parse_md_to_docx(doc, md_text: str, source_label: str):
    """פורס Markdown בסיסי ומוסיף לדוקומנט."""

    add_heading(doc, source_label, level=1)
    add_separator(doc)

    lines = md_text.splitlines()

    for line in lines:
        stripped = line.strip()

        # דלג על שורות מטא (HTML comments, שורות ריקות כפולות)
        if stripped.startswith("<!--") or stripped.startswith("-->"):
            continue

        # כותרות
        if stripped.startswith("### "):
            add_heading(doc, stripped[4:], level=3)
        elif stripped.startswith("## "):
            # נקה [ ] / [x] / [~] מכותרות inbox
            text = re.sub(r"^\[.\]\s*", "", stripped[3:]).strip()
            add_heading(doc, text, level=2)
        elif stripped.startswith("# "):
            add_heading(doc, stripped[2:], level=1)
        elif stripped.startswith("---"):
            add_separator(doc)
        elif stripped == "":
            doc.add_paragraph()
        else:
            # נקה Markdown בסיסי
            text = re.sub(r"\*\*(.*?)\*\*", r"\1", stripped)   # bold
            text = re.sub(r"\*(.*?)\*", r"\1", text)            # italic
            text = re.sub(r"\[([^\]]+)\]\((https?://[^\)]+)\)",  # links
                          lambda m: f"{m.group(1)} ({m.group(2)})", text)
            text = re.sub(r"^[-•]\s*", "• ", text)             # bullets

            # נקה שורות ריקות של Telegram (🔗 מקור בלי קישור)
            if text.strip() in ("🔗 מקור", ""):
                continue

            add_body_paragraph(doc, text)


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Export Newsletter to Word")
    parser.add_argument("--month", type=str, help="חודש (MM, ברירת מחדל: נוכחי)")
    parser.add_argument("--year",  type=str, help="שנה (YYYY, ברירת מחדל: נוכחית)")
    args = parser.parse_args()

    now   = datetime.now()
    month = args.month or f"{now.month:02d}"
    year  = args.year  or str(now.year)
    tag   = f"{month}-{year}"

    draft_path    = OUTPUT_DIR / f"draft_{tag}.md"
    telegram_path = OUTPUT_DIR / f"Telegram_AI_News_{tag}.md"
    docx_path     = DOCX_DIR   / f"Newsletter_{tag}.docx"

    DOCX_DIR.mkdir(parents=True, exist_ok=True)

    # ── בדיקת קבצי מקור ──
    missing = []
    if not draft_path.exists():
        missing.append(str(draft_path))
    if not telegram_path.exists():
        missing.append(str(telegram_path))

    if missing:
        print("⚠  קבצים חסרים:", file=sys.stderr)
        for m in missing:
            print(f"   • {m}", file=sys.stderr)
        if len(missing) == 2:
            print("ERROR: אין קבצים לייצוא.", file=sys.stderr)
            sys.exit(1)

    # ── בנה DOCX ──
    try:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        print("ERROR: python-docx לא מותקן. הרץ: pip install python-docx", file=sys.stderr)
        sys.exit(1)

    doc = Document()

    # הגדרות עמוד — RTL
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    section = doc.sections[0]
    section.page_width  = Cm(21)
    section.page_height = Cm(29.7)
    section.left_margin   = Cm(2.5)
    section.right_margin  = Cm(2.5)
    section.top_margin    = Cm(2.5)
    section.bottom_margin = Cm(2.5)

    # RTL ברמת הדוקומנט
    settings = doc.settings.element
    docDefaults = settings.find(qn("w:docDefaults"))
    if docDefaults is None:
        docDefaults = OxmlElement("w:docDefaults")
        settings.append(docDefaults)

    # ── כותרת ראשית ──
    add_heading(doc, f"ניוזלטר AI — {month}/{year}", level=1)
    doc.add_paragraph()

    # ── חלק 1: RSS ──
    if draft_path.exists():
        print(f"📄 קורא: {draft_path.name}")
        draft_text = draft_path.read_text(encoding="utf-8")
        parse_md_to_docx(doc, draft_text, "חדשות AI — RSS")
        doc.add_paragraph()

    # ── חלק 2: טלגרם ──
    if telegram_path.exists():
        print(f"📄 קורא: {telegram_path.name}")
        telegram_text = telegram_path.read_text(encoding="utf-8")
        parse_md_to_docx(doc, telegram_text, "חדשות AI — טלגרם (DT_Spotlight)")

    # ── שמור ──
    doc.save(str(docx_path))
    print(f"\n✓  קובץ וורד נשמר: {docx_path}")


if __name__ == "__main__":
    main()
