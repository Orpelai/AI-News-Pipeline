"""
fetch_news.py — AI News Fetcher for Newsletter
===============================================
RSS → Gemini filter → Hebrew → Monthly draft Markdown (no UI)

Usage:
  python fetch_news.py              ← ריצה יומית: מושך + מסנן + מוסיף לטיוטה
  python fetch_news.py --days 7     ← מסתכל אחורה 7 ימים
  python fetch_news.py --articles 3 ← בחר עד 3 כתבות (ברירת מחדל: 5)
  python fetch_news.py --close-loop ← לאחר עריכת הטיוטה: לומד מהבחירות שלך
"""

import json
import os
import re
import sys
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Fix Windows Hebrew terminal encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import feedparser
from dotenv import load_dotenv
from google import genai

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR     = Path(__file__).parent
OUTPUT_DIR   = BASE_DIR / "output"
SEEN_URLS    = BASE_DIR / "seen_urls.json"
LEARNING_LOG = BASE_DIR / "learning_log.json"
SNAPSHOT     = BASE_DIR / "last_run_snapshot.json"
PROMPT_FILE  = BASE_DIR / "02-prompts" / "content" / "search_ai_news.txt"
SAMPLE_FILE  = BASE_DIR.parent / "B-brain" / "02-my-samples" / "01-content" / "sample-01.md"
CONFIG_FILE  = BASE_DIR / "news_config.json"


# ── Config ─────────────────────────────────────────────────────────────────
def load_config() -> dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"max_articles": 5, "rss_sources": []}


def get_draft_path(dt: datetime) -> Path:
    """Monthly draft: output/draft_MM-YYYY.md"""
    OUTPUT_DIR.mkdir(exist_ok=True)
    return OUTPUT_DIR / f"draft_{dt.strftime('%m-%Y')}.md"


# ── Seen-URLs memory ────────────────────────────────────────────────────────
def load_seen_urls() -> set:
    if SEEN_URLS.exists():
        with open(SEEN_URLS, "r", encoding="utf-8") as f:
            return set(json.load(f).get("urls", []))
    return set()


def save_seen_urls(new_urls: list):
    existing = load_seen_urls()
    combined = list(existing | {u for u in new_urls if u})[-3000:]
    with open(SEEN_URLS, "w", encoding="utf-8") as f:
        json.dump({"urls": combined, "updated": datetime.now().isoformat()}, f, indent=2)
    print(f"  🧠 seen_urls: {len(combined)} כתובות בזיכרון")


# ── Learning log ────────────────────────────────────────────────────────────
def load_learning_log() -> dict:
    if LEARNING_LOG.exists():
        with open(LEARNING_LOG, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"kept": [], "rejected": [], "runs": []}


# ── RSS Fetch ───────────────────────────────────────────────────────────────
def fetch_rss(sources: list, days_back: int) -> list:
    """Fetch articles from RSS, filtered to the last N days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
    articles = []

    for source in sources:
        print(f"  📡 {source['name']}...", end=" ", flush=True)
        try:
            feed = feedparser.parse(source["url"])
            count = 0
            for entry in feed.entries:
                # Parse date
                pub = None
                for attr in ("published_parsed", "updated_parsed"):
                    val = getattr(entry, attr, None)
                    if val:
                        try:
                            pub = datetime(*val[:6], tzinfo=timezone.utc)
                            break
                        except Exception:
                            pass

                if pub and pub < cutoff:
                    continue

                url = entry.get("link", "").strip()
                if not url:
                    continue

                summary = ""
                if hasattr(entry, "summary"):
                    summary = re.sub(r"<[^>]+>", "", entry.summary).strip()[:400]

                articles.append({
                    "source":    source["name"],
                    "title":     entry.get("title", "").strip(),
                    "url":       url,
                    "summary":   summary,
                    "published": pub.strftime("%Y-%m-%d %H:%M") if pub else "unknown",
                })
                count += 1
            print(f"{count} כתבות")
        except Exception as e:
            print(f"שגיאה: {e}")

    print(f"\n  סה\"כ: {len(articles)} כתבות מ-RSS")
    return articles


# ── Gemini prompt ───────────────────────────────────────────────────────────
def build_prompt(articles: list, base_prompt: str, sample: str,
                 learning: dict, max_articles: int) -> str:

    # Learning context (last 10 kept / rejected)
    kept_titles     = [k.get("title", "") for k in learning.get("kept", [])[-10:]]
    rejected_titles = [r.get("title", "") for r in learning.get("rejected", [])[-10:]]

    learning_block = ""
    if kept_titles or rejected_titles:
        learning_block = "\n## 🧠 LEARNING FROM PAST EDITOR CHOICES\n"
        if kept_titles:
            learning_block += "\nThe editor KEPT these — learn what she likes:\n"
            for t in kept_titles:
                learning_block += f"  ✅ {t}\n"
        if rejected_titles:
            learning_block += "\nThe editor REJECTED these — avoid similar:\n"
            for t in rejected_titles:
                learning_block += f"  ❌ {t}\n"

    # Articles block
    articles_block = "\n## 📰 ARTICLES TO EVALUATE\n\n"
    for i, a in enumerate(articles, 1):
        articles_block += f"### Article {i}\n"
        articles_block += f"**Source:** {a['source']}\n"
        articles_block += f"**Title:** {a['title']}\n"
        articles_block += f"**URL:** {a['url']}\n"
        articles_block += f"**Published:** {a['published']}\n"
        if a["summary"]:
            articles_block += f"**Summary:** {a['summary']}\n"
        articles_block += "\n"

    # Output instructions
    instructions = f"""
## 📋 YOUR TASK

From the articles above, select up to **{max_articles}** that best match the selection criteria.

**OUTPUT FORMAT — strict Markdown, in Hebrew:**

### [מספר]. [כותרת דרמטית בעברית]
🔗 [כתובת המאמר המקורית]
[4–6 משפטים בעברית — כתיבה עיתונאית, טבעית, לא מתורגמת]

---

## HEBREW STYLE REFERENCE (copy this tone exactly):

{sample}

**MANDATORY RULES:**
- Hebrew must sound native — written originally in Hebrew, NOT translated from English
- Emotion, surprise, and tension are essential ingredients
- Return ONLY the selected articles in the format above — nothing else
- If fewer than {max_articles} articles qualify, return fewer — quality over quantity
"""

    # Adapt base prompt: replace "find stories" with "select from provided articles"
    adapted = base_prompt \
        .replace("Your mission is to find ONLY",
                 "Your mission is to SELECT from the provided articles ONLY") \
        .replace("Return ONLY 3 stories, only the strongest ones.",
                 f"Return up to {max_articles} stories, only the strongest ones.")

    return adapted + learning_block + articles_block + instructions


# ── Gemini call ─────────────────────────────────────────────────────────────
def call_gemini(api_key: str, prompt: str) -> str:
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
    )
    return response.text.strip()


# ── Draft append ────────────────────────────────────────────────────────────
MONTHS_HE = {
    1:"ינואר", 2:"פברואר", 3:"מרץ", 4:"אפריל",
    5:"מאי",   6:"יוני",   7:"יולי", 8:"אוגוסט",
    9:"ספטמבר",10:"אוקטובר",11:"נובמבר",12:"דצמבר"
}

def append_to_draft(draft_path: Path, content: str, dt: datetime, checked: int):
    """Create or append to the monthly draft Markdown file."""
    if not draft_path.exists():
        header  = f"# 📰 טיוטת ניוזלטר — {MONTHS_HE[dt.month]} {dt.year}\n\n"
        header += "> **הוראות עריכה:** מחקי כתבות שלא מעניינות אותך.\n"
        header += "> לאחר העריכה הרץ: `python fetch_news.py --close-loop`\n\n"
        header += "---\n"
        draft_path.write_text(header, encoding="utf-8")
        print(f"  📄 טיוטה חדשה נוצרה: {draft_path.name}")

    run_block  = f"\n\n## ⏱️ ריצה: {dt.strftime('%d.%m.%Y')} | {dt.strftime('%H:%M')}"
    run_block += f" | {checked} כתבות נבדקו\n\n"
    run_block += content
    run_block += "\n\n---"

    with open(draft_path, "a", encoding="utf-8") as f:
        f.write(run_block)


# ── Snapshot (for close-loop learning) ─────────────────────────────────────
def save_snapshot(selected: list, run_date: str):
    with open(SNAPSHOT, "w", encoding="utf-8") as f:
        json.dump({
            "run_date": run_date,
            "articles": [{"title": a["title"], "url": a["url"]} for a in selected]
        }, f, ensure_ascii=False, indent=2)


# ── Close-loop ──────────────────────────────────────────────────────────────
def run_close_loop(draft_path: Path):
    """
    After manual editing: compare snapshot vs current draft.
    URLs removed from draft = rejected. URLs still present = kept.
    Updates learning_log.json.
    """
    if not SNAPSHOT.exists():
        print("  ⚠️  אין snapshot. הרץ קודם ריצה רגילה.")
        return
    if not draft_path.exists():
        print("  ⚠️  קובץ טיוטה לא נמצא.")
        return

    with open(SNAPSHOT, "r", encoding="utf-8") as f:
        snap = json.load(f)

    draft_text = draft_path.read_text(encoding="utf-8")
    log = load_learning_log()

    kept, rejected = [], []
    for art in snap.get("articles", []):
        entry = {"title": art["title"], "url": art["url"], "date": snap["run_date"]}
        if art["url"] and art["url"] in draft_text:
            kept.append(entry)
        else:
            rejected.append(entry)

    log["kept"]     = (log["kept"]     + kept)[-100:]
    log["rejected"] = (log["rejected"] + rejected)[-100:]
    log["runs"].append({
        "date":     snap["run_date"],
        "kept":     len(kept),
        "rejected": len(rejected),
    })
    log["runs"] = log["runs"][-50:]

    with open(LEARNING_LOG, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)

    print(f"  ✅ למידה עודכנה: {len(kept)} נשמרו | {len(rejected)} נדחו")
    print(f"  📊 סה\"כ בזיכרון: {len(log['kept'])} מועדפות | {len(log['rejected'])} נדחות")


# ── Main ────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="AI News Fetcher — Newsletter")
    parser.add_argument("--days",       type=int, default=1,
                        help="כמה ימים אחורה לחפש (ברירת מחדל: 1)")
    parser.add_argument("--articles",   type=int, default=None,
                        help="מקסימום כתבות לבחור (ברירת מחדל: לפי config)")
    parser.add_argument("--close-loop", action="store_true",
                        help="לאחר עריכת הטיוטה: תעד מה שמרת/מחקת כלמידה")
    args = parser.parse_args()

    # Load .env from T-tools directory
    load_dotenv(BASE_DIR / ".env")
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY לא נמצא ב-.env")
        sys.exit(1)

    now        = datetime.now()
    draft_path = get_draft_path(now)
    config     = load_config()
    max_arts   = args.articles or config.get("max_articles", 5)

    # ── Close-loop mode ────────────────────────────────────────────────────
    if args.close_loop:
        print(f"\n🔄 סוגרים לופ — לומדים מהבחירות שלך...")
        run_close_loop(draft_path)
        return

    # ── Fetch mode ─────────────────────────────────────────────────────────
    print(f"\n{'='*55}")
    print(f"  AI News Fetcher — {now.strftime('%d.%m.%Y %H:%M')}")
    print(f"  חיפוש: {args.days} יום/ים אחרונים | עד {max_arts} כתבות")
    print(f"{'='*55}\n")

    # Step 1: Fetch RSS
    print("שלב 1: מושך כתבות מ-RSS...")
    articles = fetch_rss(config.get("rss_sources", []), args.days)

    if not articles:
        print("\n⚠️  לא נמצאו כתבות. נסי שוב מאוחר יותר.")
        return

    # Step 2: Filter already-seen URLs
    seen = load_seen_urls()
    fresh = [a for a in articles if a["url"] not in seen]
    if len(articles) - len(fresh):
        print(f"  🧠 {len(articles) - len(fresh)} כתבות כבר עובדו — מסוננות")
    print(f"  {len(fresh)} כתבות חדשות לעיבוד\n")

    if not fresh:
        print("✅ כל הכתבות כבר עובדו. אין חדש.")
        return

    # Step 3: Build prompt
    print("שלב 2: מכין פרומפט...")
    base_prompt  = PROMPT_FILE.read_text(encoding="utf-8")
    sample       = SAMPLE_FILE.read_text(encoding="utf-8") if SAMPLE_FILE.exists() else ""
    learning_log = load_learning_log()
    prompt       = build_prompt(fresh, base_prompt, sample, learning_log, max_arts)

    # Step 4: Call Gemini
    print(f"שלב 3: שולח {len(fresh)} כתבות ל-Gemini...")
    try:
        result = call_gemini(api_key, prompt)
    except Exception as e:
        print(f"❌ שגיאת Gemini: {e}")
        sys.exit(1)

    # Step 5: Append to draft
    print("שלב 4: מוסיף לטיוטה...")
    append_to_draft(draft_path, result, now, len(fresh))

    # Step 6: Save snapshot for close-loop learning
    selected_urls = re.findall(r"🔗\s*(https?://\S+)", result)
    selected      = [a for a in fresh if a["url"] in selected_urls]
    save_snapshot(selected, now.strftime("%Y-%m-%d"))

    # Step 7: Mark all fetched URLs as seen
    save_seen_urls([a["url"] for a in fresh])

    # Done
    print(f"\n{'='*55}")
    print(f"  ✅ הושלם!")
    print(f"  {len(selected_urls)} כתבות נבחרו מתוך {len(fresh)} שנבדקו")
    print(f"  📄 טיוטה: {draft_path}")
    print(f"\n  הצעדים הבאים:")
    print(f"  1. פתחי את {draft_path.name}")
    print(f"  2. מחקי כתבות שלא מעניינות אותך")
    print(f"  3. הרץ: python fetch_news.py --close-loop")
    print(f"     (המערכת תלמד מהבחירות שלך לריצה הבאה)")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    main()
