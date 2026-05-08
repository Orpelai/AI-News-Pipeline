#!/usr/bin/env python3
"""
AI News Pipeline — export_newsletter.py (v3)
=============================================
מאחד את שני קבצי הטיוטה החודשיים לשני קבצי Word:
  1. Newsletter_mm-yyyy.docx       ← עברית (RTL)
  2. Newsletter_mm-yyyy_EN.docx    ← אנגלית (LTR), תורגם ע"י Claude

שינויים ב-v3:
  - ייצוא כפול: עברית + אנגלית
  - אין כותרות-על "חדשות AI" / "חדשות AI — טלגרם"
  - קישורי RSS: hyperlink על מילה רלוונטית במשפט הראשון
  - קישורי טלגרם: hyperlink על שם הכלי/מוצר
  - כותרת חברה מופיעה פעם אחת עם כל הפריטים תחתיה
  - ניקוי כפילויות

שימוש:
  python export_newsletter.py              # החודש הנוכחי
  python export_newsletter.py --month 03 --year 2026
"""

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path("C:/Users/Or/Dropbox/Claude-Code/Claude-Projects/AI_News")
OUTPUT_DIR = BASE_DIR / "Tools" / "output"
DOCX_DIR   = BASE_DIR / "Output"

# ─── Style ────────────────────────────────────────────────────────────────────
COLOR_HEADING = "C00000"
COLOR_TEXT    = "3D3081"
COLOR_LINK    = "1155CC"
FONT_NAME     = "Tahoma"
FONT_SIZE     = 12

COMPANY_ORDER    = ["OpenAI", "Google", "Anthropic", "Microsoft"]
COMPANY_LABELS_HE = {
    "OpenAI":    "חידושים של Open AI",
    "Google":    "חידושים של Google",
    "Anthropic": "חידושים של Anthropic",
    "Microsoft": "חידושים של Microsoft",
}
COMPANY_LABELS_EN = {
    "OpenAI":    "OpenAI Updates",
    "Google":    "Google Updates",
    "Anthropic": "Anthropic Updates",
    "Microsoft": "Microsoft Updates",
}
COMPANY_NAME_MAP = {
    "Open AI": "OpenAI", "OpenAI": "OpenAI",
    "Google": "Google", "Anthropic": "Anthropic", "Microsoft": "Microsoft",
}


def hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


# ─── DOCX low-level helpers ───────────────────────────────────────────────────
def _plain_run(para, text: str, bold: bool = False, rtl: bool = True):
    from docx.shared import Pt, RGBColor
    from docx.oxml import OxmlElement
    if not text:
        return
    r = para.add_run(text)
    r.font.name  = FONT_NAME
    r.font.size  = Pt(FONT_SIZE)
    r.font.color.rgb = RGBColor(*hex_to_rgb(COLOR_TEXT))
    r.bold = bold
    if rtl:
        r._r.get_or_add_rPr().append(OxmlElement("w:rtl"))


def _hyperlink_run(para, text: str, url: str, rtl: bool = True):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    r_id = para.part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hl  = OxmlElement("w:hyperlink")
    hl.set(qn("r:id"), r_id)
    r   = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")

    u = OxmlElement("w:u");     u.set(qn("w:val"), "single");    rPr.append(u)
    c = OxmlElement("w:color"); c.set(qn("w:val"), COLOR_LINK);  rPr.append(c)
    fn = OxmlElement("w:rFonts")
    fn.set(qn("w:ascii"), FONT_NAME); fn.set(qn("w:hAnsi"), FONT_NAME)
    rPr.append(fn)
    sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(FONT_SIZE * 2)); rPr.append(sz)
    if rtl:
        rPr.append(OxmlElement("w:rtl"))
    r.append(rPr)

    t = OxmlElement("w:t")
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(t)
    hl.append(r)
    para._p.append(hl)


def add_heading(doc, text: str, level: int = 1, rtl: bool = True):
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement

    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT
    if rtl:
        pPr = para._p.get_or_add_pPr()
        pPr.append(OxmlElement("w:bidi"))

    r = para.add_run(text)
    r.bold = True
    r.font.name  = FONT_NAME
    r.font.size  = Pt(FONT_SIZE)
    r.font.color.rgb = RGBColor(*hex_to_rgb(COLOR_HEADING))
    if rtl:
        r._r.get_or_add_rPr().append(OxmlElement("w:rtl"))


def add_para_with_link(doc, text: str, anchor: str, url: str,
                        bullet: bool = False, rtl: bool = True):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement

    display = ("• " + text) if bullet else text
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT
    if rtl:
        pPr = para._p.get_or_add_pPr()
        pPr.append(OxmlElement("w:bidi"))

    if anchor and url and anchor in display:
        idx    = display.find(anchor)
        before = display[:idx]
        after  = display[idx + len(anchor):]
        if before:
            _plain_run(para, before, rtl=rtl)
        _hyperlink_run(para, anchor, url, rtl=rtl)
        if after:
            _plain_run(para, after, rtl=rtl)
    else:
        _plain_run(para, display, rtl=rtl)

    return para


# ─── Anchor detection ─────────────────────────────────────────────────────────
def find_anchor_telegram(summary: str) -> str:
    m = re.match(r'^([\w\s\-\.\/\(\)]{2,40}?)\s+-\s', summary)
    if m:
        c = m.group(1).strip()
        if len(c) > 1:
            return c
    m = re.match(r'^([A-Z][a-zA-Z0-9\s\.\-]{1,30})', summary)
    if m:
        return m.group(1).strip()
    words = summary.split()
    return " ".join(words[:3]) if len(words) >= 3 else summary


def find_anchor_rss(body: str) -> str:
    first = re.split(r"[.!?\n]", body)[0].strip()
    m = re.search(r"[A-Z][a-zA-Z0-9\s\.\-]{2,25}", first)
    if m:
        return m.group(0).strip()
    words = first.split()
    return " ".join(words[:3]) if len(words) >= 3 else first[:30]


# ─── Headline ─────────────────────────────────────────────────────────────────
def read_headline(month: str, year: str) -> tuple[str, str] | None:
    """
    קורא כותרת ראשית מ-Tools/output/headline_mm-yyyy.md.
    מחזיר (hebrew_title, english_title) או None אם הקובץ לא קיים / לא תקין.

    פורמט הקובץ:
        ---
        month: 04-2026
        ---

        # Hebrew
        <כותרת עברית>

        # English
        <English headline>
    """
    path = OUTPUT_DIR / f"headline_{month}-{year}.md"
    if not path.exists():
        return None

    text = path.read_text(encoding="utf-8")
    he_match = re.search(r"#\s*Hebrew\s*\n+(.+?)(?=\n#|\Z)", text, re.DOTALL)
    en_match = re.search(r"#\s*English\s*\n+(.+?)(?=\n#|\Z)", text, re.DOTALL)
    if not (he_match and en_match):
        return None

    he = he_match.group(1).strip().splitlines()[0].strip()
    en = en_match.group(1).strip().splitlines()[0].strip()
    if not (he and en):
        return None
    return he, en


# ─── Parsing ──────────────────────────────────────────────────────────────────
def parse_rss(text: str) -> list[dict]:
    articles:  list[dict] = []
    seen_urls: set[str]   = set()

    pattern = re.compile(
        r"##\s*\[([^\]]*)\]\s*(.+?)\n"
        r"(https?://\S+)\n"
        r"(.*?)(?=\n---|\n##\s*\[|\Z)",
        re.DOTALL,
    )
    for m in pattern.finditer(text):
        status = m.group(1).strip().lower()
        if status == "~":
            continue
        title = re.sub(r"^\[?\d+\]?\s*", "", m.group(2).strip()).strip()
        title = re.sub(r"^[-•]\s*", "", title).strip()
        url   = m.group(3).strip()
        if url in seen_urls:
            continue
        seen_urls.add(url)
        body = m.group(4).strip()
        body = re.sub(r"\*\*(.*?)\*\*", r"\1", body)
        body = re.sub(r"\*(.*?)\*",     r"\1", body)
        body = re.sub(r"\[([^\]]+)\]\((https?://[^\)]+)\)", r"\1", body)
        body = re.sub(r"\n?---+\n?", " ", body).strip()
        if title and url and body:
            articles.append({"title": title, "url": url, "body": body})
    return articles


def parse_telegram(text: str) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {c: [] for c in COMPANY_ORDER}
    seen:   dict[str, set[str]]   = {c: set() for c in COMPANY_ORDER}
    cur: str | None = None

    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("<!--") or s == "---":
            continue
        if re.match(r"^#\s+חדשות", s):
            cur = None
            continue
        m = re.match(r"^##\s*חידושים של\s*(.+)$", s)
        if m:
            cur = COMPANY_NAME_MAP.get(m.group(1).strip())
            continue
        if s.startswith("- ") and cur and cur in result:
            item   = s[2:].strip()
            source = ""
            src_m  = re.search(r"\[🔗[^\]]*\]\(([^\)]+)\)", item)
            if src_m:
                source = src_m.group(1)
                item   = re.sub(r"\s*\[🔗[^\]]*\]\([^\)]+\)", "", item).strip()
            item = item.replace(" — ", " - ").replace("—", "-")
            key  = re.sub(r"\s+", " ", item[:60]).strip()
            if key and key not in seen[cur]:
                seen[cur].add(key)
                result[cur].append({"summary": item, "source": source})
        elif s.startswith("[🔗") and cur and cur in result and result[cur]:
            src_m = re.search(r"\[🔗[^\]]*\]\(([^\)]+)\)", s)
            if src_m and not result[cur][-1]["source"]:
                result[cur][-1]["source"] = src_m.group(1)
    return result


# ─── Translation ──────────────────────────────────────────────────────────────
def translate_to_english(articles: list[dict], tg: dict[str, list[dict]]) -> tuple:
    """
    שולח את כל התוכן ל-Claude לתרגום לאנגלית בקריאה אחת.
    מחזיר (translated_articles, translated_tg) — אותו מבנה בדיוק.
    """
    lines = []

    # RSS
    for i, art in enumerate(articles):
        lines.append(f"===RSS_TITLE_{i}===")
        lines.append(art["title"])
        lines.append(f"===RSS_BODY_{i}===")
        lines.append(art["body"])

    # Telegram
    for company in COMPANY_ORDER:
        items = tg.get(company, [])
        for j, item in enumerate(items):
            lines.append(f"===TG_{company}_{j}===")
            lines.append(item["summary"])

    if not lines:
        return articles, tg

    content = "\n".join(lines)
    prompt = f"""Translate the following Hebrew newsletter content to English.
Rules:
- Keep product names, company names, technical terms, and URLs exactly as-is
- Translate titles to be SHORT (max 6 words), punchy, and engaging — not literal
- Translate body text to natural, conversational English — not academic
- Maintain the exact section markers (===...===) in your output
- Output ONLY the translated content with the markers, nothing else

{content}"""

    result = subprocess.run(
        ["claude", "--print", "--disable-slash-commands",
         "--system-prompt",
         "You are a professional translator. Follow instructions exactly. Output ONLY the translated content with the section markers."],
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
        cwd=str(Path.home()),
    )

    raw = result.stdout.strip()

    # Parse translated articles
    t_articles = [dict(a) for a in articles]  # deep copy
    for i, art in enumerate(t_articles):
        title_m = re.search(
            rf"===RSS_TITLE_{i}===\s*(.*?)\s*(?====|$)", raw, re.DOTALL)
        body_m  = re.search(
            rf"===RSS_BODY_{i}===\s*(.*?)\s*(?====|$)", raw, re.DOTALL)
        if title_m:
            art["title"] = title_m.group(1).strip()
        if body_m:
            art["body"]  = body_m.group(1).strip()

    # Parse translated telegram items
    t_tg: dict[str, list[dict]] = {c: [] for c in COMPANY_ORDER}
    for company in COMPANY_ORDER:
        items = tg.get(company, [])
        for j, item in enumerate(items):
            t_item = dict(item)  # keep source URL
            m = re.search(
                rf"===TG_{company}_{j}===\s*(.*?)\s*(?====|$)", raw, re.DOTALL)
            if m:
                t_item["summary"] = m.group(1).strip()
            t_tg[company].append(t_item)

    return t_articles, t_tg


# ─── Document builder ─────────────────────────────────────────────────────────
def build_doc(articles: list[dict], tg: dict[str, list[dict]],
              title: str, company_labels: dict, rtl: bool) -> "Document":
    from docx import Document
    from docx.shared import Cm

    doc     = Document()
    section = doc.sections[0]
    section.page_width    = Cm(21);   section.page_height   = Cm(29.7)
    section.left_margin   = Cm(2.5);  section.right_margin  = Cm(2.5)
    section.top_margin    = Cm(2.5);  section.bottom_margin = Cm(2.5)

    add_heading(doc, title, level=1, rtl=rtl)
    doc.add_paragraph()

    # RSS articles
    for art in articles:
        add_heading(doc, art["title"], level=2, rtl=rtl)
        anchor = find_anchor_rss(art["body"])
        add_para_with_link(doc, art["body"], anchor, art["url"], rtl=rtl)
        doc.add_paragraph()

    # Telegram by company
    for company in COMPANY_ORDER:
        items = tg.get(company, [])
        if not items:
            continue
        add_heading(doc, company_labels[company], level=2, rtl=rtl)
        for item in items:
            anchor = find_anchor_telegram(item["summary"])
            add_para_with_link(
                doc, item["summary"], anchor, item["source"],
                bullet=True, rtl=rtl,
            )
        doc.add_paragraph()

    return doc


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Export Newsletter to Word (v3)")
    parser.add_argument("--month", type=str)
    parser.add_argument("--year",  type=str)
    args = parser.parse_args()

    now   = datetime.now()
    month = args.month or f"{now.month:02d}"
    year  = args.year  or str(now.year)
    tag   = f"{month}-{year}"

    draft_path    = OUTPUT_DIR / f"draft_{tag}.md"
    telegram_path = OUTPUT_DIR / f"Telegram_AI_News_{tag}.md"
    docx_he_path  = DOCX_DIR   / f"Newsletter_{tag}.docx"
    docx_en_path  = DOCX_DIR   / f"Newsletter_{tag}_EN.docx"
    DOCX_DIR.mkdir(parents=True, exist_ok=True)

    missing = [str(p) for p in [draft_path, telegram_path] if not p.exists()]
    if missing:
        print("⚠  קבצים חסרים:", file=sys.stderr)
        for p in missing:
            print(f"   • {p}", file=sys.stderr)
        if len(missing) == 2:
            sys.exit(1)

    try:
        from docx import Document
    except ImportError:
        print("ERROR: pip install python-docx", file=sys.stderr)
        sys.exit(1)

    # ── פרסור ──
    articles = []
    tg: dict[str, list[dict]] = {c: [] for c in COMPANY_ORDER}

    if draft_path.exists():
        print(f"📄 קורא: {draft_path.name}")
        articles = parse_rss(draft_path.read_text(encoding="utf-8"))
        print(f"   {len(articles)} כתבות RSS")

    if telegram_path.exists():
        print(f"📄 קורא: {telegram_path.name}")
        tg = parse_telegram(telegram_path.read_text(encoding="utf-8"))
        total_tg = sum(len(v) for v in tg.values())
        print(f"   {total_tg} פריטי טלגרם")

    # ── כותרת ראשית ──
    headline = read_headline(month, year)
    if headline:
        he_title, en_title = headline
        print(f"\n📰 כותרת מותאמת:")
        print(f"   עברית:  {he_title}")
        print(f"   אנגלית: {en_title}")
    else:
        he_title = f"ניוזלטר AI, {month}/{year}"
        en_title = f"AI Newsletter, {month}/{year}"
        print(f"\n📰 לא נמצא קובץ headline, שימוש בברירת מחדל")

    # ── עברית ──
    print("\n✍  בונה גרסה עברית...")
    doc_he = build_doc(
        articles, tg,
        title=he_title,
        company_labels=COMPANY_LABELS_HE,
        rtl=True,
    )
    doc_he.save(str(docx_he_path))
    print(f"✓  עברית נשמרה: {docx_he_path}")

    # ── תרגום ──
    print("\n🌐 מתרגם לאנגלית...")
    t_articles, t_tg = translate_to_english(articles, tg)

    # ── אנגלית ──
    print("✍  בונה גרסה אנגלית...")
    doc_en = build_doc(
        t_articles, t_tg,
        title=en_title,
        company_labels=COMPANY_LABELS_EN,
        rtl=False,
    )
    doc_en.save(str(docx_en_path))
    print(f"✓  אנגלית נשמרה: {docx_en_path}")


if __name__ == "__main__":
    main()
