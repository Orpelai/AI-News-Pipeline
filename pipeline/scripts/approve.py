#!/usr/bin/env python3
"""
AI News Pipeline — approve.py
================================
מעביר כתבות מאושרות מה-inbox לקובץ הטיוטה החודשי.
מעדכן את learning_log כדי שה-AI ילמד מהבחירות שלך.

שימוש:
  python approve.py                 # חודש נוכחי
  python approve.py --month 2026-03 # חודש ספציפי

תהליך:
  1. פתח את pipeline/inbox/inbox_YYYY-MM.md
  2. שנה [ ] → [x]  לכתבות שמעניינות אותך
  3. שנה [ ] → [~]  לכתבות שדחית (אופציונלי — עוזר ללמידה)
  4. הרץ: python approve.py
"""

import argparse
import re
from datetime import datetime
from pathlib import Path

# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR     = Path("C:/Users/Or/Dropbox/Claude-Code/Claude-Projects/AI_News")
PIPELINE_DIR = BASE_DIR / "pipeline"
INBOX_DIR    = PIPELINE_DIR / "inbox"
DRAFT_DIR    = PIPELINE_DIR / "draft"
LEARNING_LOG = PIPELINE_DIR / "learning" / "learning_log.md"


# ─── Month helpers ────────────────────────────────────────────────────────────
def get_month_str(month_arg=None) -> str:
    if month_arg:
        return month_arg
    now = datetime.now()
    return f"{now.year}-{now.month:02d}"


# ─── Parse inbox ──────────────────────────────────────────────────────────────
def parse_articles(text: str) -> list:
    """
    מנתח את ה-inbox ומחזיר רשימה של כתבות.
    כל כתבה: { status, title, url, description, raw_title }
    """
    articles = []

    # מצא כל כותרת כתבה: ## [x] / ## [ ] / ## [~] / ## [✓]
    pattern = re.compile(
        r"## \[(.)\] (.+?)\n"           # ## [X] כותרת
        r"\*\*קישור:\*\* (.+?)\n"       # **קישור:** URL
        r"\*\*תיאור:\*\* (.+?)(?=\n---|\Z)",  # **תיאור:** ...
        re.DOTALL
    )

    for match in pattern.finditer(text):
        status      = match.group(1)    # ' ', 'x', '~', '✓'
        title       = match.group(2).strip()
        url         = match.group(3).strip()
        description = match.group(4).strip()

        articles.append({
            "status":      status,
            "title":       title,
            "url":         url,
            "description": description,
        })

    return articles


# ─── Format for draft ─────────────────────────────────────────────────────────
def format_for_draft(article: dict, position: int) -> str:
    return (
        f"## {position}. {article['title']}\n"
        f"**קישור:** {article['url']}\n\n"
        f"{article['description']}\n"
    )


# ─── Learning log ─────────────────────────────────────────────────────────────
def update_learning_log(articles: list, month_str: str):
    """
    מתעד את הבחירות ב-learning_log.md.
    זה מה שמאפשר ל-AI ללמוד את ההעדפות שלך לאורך זמן.
    """
    LEARNING_LOG.parent.mkdir(parents=True, exist_ok=True)

    approved = [a for a in articles if a["status"] == "x"]
    rejected = [a for a in articles if a["status"] == "~"]

    if not approved and not rejected:
        return  # אין מה לתעד

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"\n### {now_str} | חודש: {month_str}\n"]

    if approved:
        lines.append(f"**אושרו ({len(approved)}):**")
        for a in approved:
            lines.append(f"- ✓ {a['title']}")
            lines.append(f"  {a['url']}")

    if rejected:
        lines.append(f"\n**נדחו ({len(rejected)}):**")
        for a in rejected:
            lines.append(f"- ✗ {a['title']}")
            lines.append(f"  {a['url']}")

    lines.append("")

    if not LEARNING_LOG.exists():
        LEARNING_LOG.write_text(
            "# Learning Log — AI News Pipeline\n\n"
            "<!-- הקובץ הזה מתעד מה אישרת ומה דחית. -->\n"
            "<!-- בסוף כל חודש Claude יקרא אותו ויציע שיפורים לפרומפט החיפוש. -->\n\n",
            encoding="utf-8"
        )

    with open(LEARNING_LOG, "a", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Approve articles from inbox to draft")
    parser.add_argument("--month", type=str,
                        help="חודש ספציפי (YYYY-MM). ברירת מחדל: חודש נוכחי")
    args = parser.parse_args()

    month_str  = get_month_str(args.month)
    inbox_path = INBOX_DIR / f"inbox_{month_str}.md"
    draft_path = DRAFT_DIR / f"draft_{month_str}.md"

    # ── טען inbox ──────────────────────────────────────────────────────────────
    if not inbox_path.exists():
        print(f"✗ לא נמצא inbox עבור {month_str}: {inbox_path}")
        return

    inbox_text = inbox_path.read_text(encoding="utf-8")
    articles   = parse_articles(inbox_text)

    if not articles:
        print("ℹ  לא נמצאו כתבות מפורמטות ב-inbox. בדוק שהפורמט תקין.")
        return

    approved = [a for a in articles if a["status"] == "x"]

    if not approved:
        print(
            "ℹ  לא נמצאו כתבות מאושרות.\n"
            "   פתח את inbox_YYYY-MM.md, שנה [ ] → [x] לכתבות שמעניינות אותך, ואז הרץ שוב."
        )
        return

    # ── הכן קובץ draft ────────────────────────────────────────────────────────
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)

    # ספור כתבות קיימות בדראפט כדי להמשיך מהמספר הנכון
    existing_count = 0
    if draft_path.exists():
        existing_text = draft_path.read_text(encoding="utf-8")
        existing_count = len(re.findall(r"^## \d+\.", existing_text, re.MULTILINE))
    else:
        year, month = month_str.split("-")
        draft_path.write_text(
            f"# טיוטה — {month}/{year}\n\n",
            encoding="utf-8"
        )

    # ── הוסף לדראפט ───────────────────────────────────────────────────────────
    with open(draft_path, "a", encoding="utf-8") as f:
        for i, article in enumerate(approved):
            f.write(format_for_draft(article, existing_count + i + 1))
            f.write("\n---\n\n")

    # ── סמן כ-מעובד ב-inbox: [x] → [✓] ──────────────────────────────────────
    updated_inbox = inbox_text
    for article in approved:
        updated_inbox = updated_inbox.replace(
            f"## [x] {article['title']}",
            f"## [✓] {article['title']}"
        )
    inbox_path.write_text(updated_inbox, encoding="utf-8")

    # ── עדכן learning log ─────────────────────────────────────────────────────
    update_learning_log(articles, month_str)

    # ── סיכום ─────────────────────────────────────────────────────────────────
    rejected_count = len([a for a in articles if a["status"] == "~"])

    print(f"✓  {len(approved)} כתבות הועברו לטיוטה: {draft_path}")
    if rejected_count > 0:
        print(f"✓  {rejected_count} כתבות נדחו — נרשמו ב-learning log")
    print(f"✓  Learning log עודכן: {LEARNING_LOG}")
    print(f"\n   הטיוטה כרגע מכילה {existing_count + len(approved)} כתבות.")


if __name__ == "__main__":
    main()
