#!/usr/bin/env python3
"""
AI News Pipeline — run_search.py
=================================
מאחזר כתבות מ-RSS Feeds, מסנן לפי last_run timestamp,
ומבקש מ-Claude לבחור את המעניינות ביותר ולכתוב אותן בעברית.

שימוש:
  python run_search.py                     # ברירת מחדל — מ-last_run
  python run_search.py --hours 48          # עוקף last_run (בדיקה ידנית)
  python run_search.py --count 10          # בחר 10 כתבות

דרישות:
  pip install feedparser
  Claude Code מחובר (CLAUDE_CODE_OAUTH_TOKEN או ANTHROPIC_API_KEY)
"""

import argparse
import json
import random
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# כמה כתבות מקסימום לשלוח ל-Claude בבת אחת (מניעת timeout)
MAX_CANDIDATES = 60

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR      = Path("C:/Users/Or/Dropbox/Claude-Code/Claude-Projects/AI_News")
PIPELINE_DIR  = BASE_DIR / "pipeline"
CONFIG_DIR    = PIPELINE_DIR / "config"
OUTPUT_DIR    = BASE_DIR / "Tools" / "output"
LAST_RUN_FILE = CONFIG_DIR / "last_run.json"

SETTINGS_FILE  = CONFIG_DIR / "settings.json"
RSS_FEEDS_FILE = CONFIG_DIR / "rss_feeds.txt"
SEARCH_PROMPT  = BASE_DIR / "Tools/02-prompts/search_ai_news.txt"
SAMPLE_FILE     = BASE_DIR / "Input/02-my-samples/01-content/sample-01.md"
SAMPLE_03_FILE  = BASE_DIR / "Input/02-my-samples/01-content/sample-03.md"
VOICE_DNA_FILE  = BASE_DIR / "Input/Core/voice-dna.md"


# ─── Config ───────────────────────────────────────────────────────────────────
def load_settings():
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))


def load_rss_feeds():
    lines = RSS_FEEDS_FILE.read_text(encoding="utf-8").splitlines()
    return [l.strip() for l in lines if l.strip() and not l.startswith("#")]


# ─── Last Run ─────────────────────────────────────────────────────────────────
def load_last_run() -> datetime:
    """קורא timestamp מהריצה הקודמת. ברירת מחדל: 24 שעות אחורה."""
    if LAST_RUN_FILE.exists():
        data = json.loads(LAST_RUN_FILE.read_text(encoding="utf-8"))
        ts = data.get("rss_last_run")
        if ts:
            return datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - timedelta(hours=24)


def save_last_run():
    data = {}
    if LAST_RUN_FILE.exists():
        data = json.loads(LAST_RUN_FILE.read_text(encoding="utf-8"))
    data["rss_last_run"] = datetime.now(timezone.utc).isoformat()
    LAST_RUN_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ─── Draft helpers ────────────────────────────────────────────────────────────
def get_draft_path(dt=None):
    dt = dt or datetime.now()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / f"draft_{dt.month:02d}-{dt.year}.md"


def already_in_draft(url: str, draft_path: Path) -> bool:
    """מניעת כפילויות — בודק אם ה-URL כבר מופיע בטיוטה החודשית."""
    if not draft_path.exists():
        return False
    return url in draft_path.read_text(encoding="utf-8")


# ─── RSS Fetching ─────────────────────────────────────────────────────────────
def fetch_new_articles(feed_urls: list, cutoff: datetime, draft_path: Path) -> list:
    """מאחזר כתבות שפורסמו אחרי cutoff ואינן כבר בטיוטה."""
    try:
        import feedparser
    except ImportError:
        print("ERROR: feedparser לא מותקן. הרץ: pip install feedparser", file=sys.stderr)
        sys.exit(1)

    articles = []

    for feed_url in feed_urls:
        try:
            feed = feedparser.parse(feed_url)
            source_name = feed.feed.get("title", feed_url)

            for entry in feed.entries:
                pub_raw = entry.get("published_parsed") or entry.get("updated_parsed")
                if not pub_raw:
                    continue

                pub_dt = datetime(*pub_raw[:6], tzinfo=timezone.utc)
                if pub_dt <= cutoff:
                    continue

                article_url = entry.get("link", "").strip()
                if not article_url:
                    continue

                if already_in_draft(article_url, draft_path):
                    continue

                summary = (
                    entry.get("summary") or entry.get("description") or ""
                ).strip()[:600]

                articles.append({
                    "title":     entry.get("title", "").strip(),
                    "url":       article_url,
                    "published": pub_dt.strftime("%Y-%m-%d %H:%M UTC"),
                    "source":    source_name,
                    "summary":   summary,
                })

        except Exception as e:
            print(f"⚠  פיד נכשל [{feed_url}]: {e}", file=sys.stderr)

    return articles


# ─── Claude Call ──────────────────────────────────────────────────────────────
def build_claude_prompt(articles: list, count: int,
                         search_criteria: str, voice_dna: str, sample: str,
                         sample_03: str = "") -> str:
    articles_text = "\n".join(
        f"**[{i+1}]** {a['title']}\n"
        f"מקור: {a['source']}  |  תאריך: {a['published']}\n"
        f"URL: {a['url']}\n"
        f"תקציר: {a['summary']}\n"
        for i, a in enumerate(articles)
    )

    return f"""אתה עורך ניוזלטר AI ישראלי. קיבלת {len(articles)} כתבות מ-RSS Feeds.

## קריטריונים לבחירה:
{search_criteria}

## כללי הסגנון (Voice DNA):
{voice_dna}

## דוגמה לסגנון כתיבה מהניוזלטר (sample):
{sample}

---

## המשימה:
1. בחר את {count} הכתבות המעניינות ביותר לפי הקריטריונים
2. כתוב אותן בעברית טבעית — כאילו נכתבו ישירות בעברית, לא תרגום
3. אם אין {count} כתבות מעניינות מספיק — החזר פחות (אל תמלא בחומר שגרתי)
4. אל תבחר שתי כתבות על אותו נושא/אירוע — בחר תמיד את הטובה מבין הדומות
5. השתמש במקף קצר "-" בלבד. אל תשתמש ב-em dash "—"

## פורמט פלט — חזור בדיוק על המבנה הבא לכל כתבה (בדיוק כמו בדוגמאות בsample):

---
## [ ] [כותרת בעברית - קצרה, מושכת, כמו בניוזלטר]
[URL מלא מהרשימה]
[5-6 משפטים בעברית. התחל עם עובדה מפתיעה או רגע ספציפי. הסבר מה קרה, למה זה מדהים, ומה המשמעות. סגנון שיחתי ולא תאגידי.]

---

## בדיקת איכות עברית — לפני הפלט הסופי:
{sample_03}

לאחר שכתבת את כל הכתבות, עבור על כל אחת ובדוק: האם היא דומה לדוגמאות ה"ניסוח הרע"?
אם כן — שכתב אותה כך שתדמה לדוגמאות ה"ניסוח הטוב". אל תסביר, פשוט תן את הגרסה המשופרת.

## הכתבות שנמצאו:
{articles_text}""".strip()


def call_claude_cli(prompt: str) -> str:
    """קורא ל-claude CLI דרך stdin — משתמש באימות הקיים של Claude Code."""
    import os
    result = subprocess.run(
        [
            "claude", "--print", "--disable-slash-commands",
            "--system-prompt",
            "You are a text processor. Follow the user's instructions exactly. Output ONLY the formatted result. No meta-commentary, no explanations, no notes, no preamble, no postamble.",
        ],
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=900,
        cwd=str(Path.home()),
    )
    if result.returncode != 0:
        print(f"⚠  Claude CLI שגיאה: {result.stderr[:200]}", file=sys.stderr)
    return result.stdout.strip()


# ─── Write to Draft ───────────────────────────────────────────────────────────
def append_to_draft(content: str, articles_found: int, draft_path: Path):
    now = datetime.now()

    run_marker = (
        f"\n\n---\n"
        f"<!-- run: {now.strftime('%Y-%m-%d %H:%M')} | "
        f"נמצאו ב-RSS: {articles_found} כתבות -->\n\n"
    )

    if not draft_path.exists():
        month_label = now.strftime("%m/%Y")
        header = (
            f"# טיוטת חדשות AI — {month_label}\n\n"
            f"<!-- סטטוסים: [ ] = ממתין | [x] = אושר | [~] = נדחה -->\n"
        )
        draft_path.write_text(header + run_marker + content + "\n", encoding="utf-8")
    else:
        with open(draft_path, "a", encoding="utf-8") as f:
            f.write(run_marker + content + "\n")


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="AI News RSS Pipeline")
    parser.add_argument("--hours", type=int,
                        help="עוקף last_run — כמה שעות אחורה לחפש (בדיקה ידנית)")
    parser.add_argument("--count", type=int,
                        help="כמה כתבות לבחור (עוקף settings.json)")
    args = parser.parse_args()

    settings = load_settings()
    count = args.count or settings["articles_per_run"]
    model = settings["model"]

    # קבע cutoff
    if args.hours:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=args.hours)
        print(f"⏳ מצב ידני — מאחזר כתבות מ-{args.hours} שעות אחורה...")
    else:
        cutoff = load_last_run()
        print(f"⏳ מאחזר כתבות מאז: {cutoff.strftime('%Y-%m-%d %H:%M UTC')}")

    # טען קבצי הפניה
    search_criteria = SEARCH_PROMPT.read_text(encoding="utf-8")
    voice_dna       = VOICE_DNA_FILE.read_text(encoding="utf-8")
    sample          = SAMPLE_FILE.read_text(encoding="utf-8")
    sample_03       = SAMPLE_03_FILE.read_text(encoding="utf-8") if SAMPLE_03_FILE.exists() else ""

    # קבע נתיב טיוטה
    draft_path = get_draft_path()

    # אחזר כתבות מ-RSS
    feed_urls = load_rss_feeds()
    print(f"   סורק {len(feed_urls)} RSS feeds...")
    articles = fetch_new_articles(feed_urls, cutoff, draft_path)

    if not articles:
        print("ℹ  לא נמצאו כתבות חדשות מאז הריצה האחרונה.")
        if not args.hours:
            save_last_run()
        return

    print(f"✓  נמצאו {len(articles)} כתבות חדשות → שולח ל-Claude לסינון ותרגום...")

    # הגבל מספר המועמדים כדי למנוע timeout
    if len(articles) > MAX_CANDIDATES:
        articles = random.sample(articles, MAX_CANDIDATES)
        print(f"   (ממוין ל-{MAX_CANDIDATES} מועמדים אקראיים לפני שליחה ל-Claude)")

    # שלח ל-Claude
    prompt = build_claude_prompt(articles, count, search_criteria, voice_dna, sample, sample_03)
    result = call_claude_cli(prompt)

    # כתוב לטיוטה
    append_to_draft(result, len(articles), draft_path)

    print(f"✓  נשמר ב: {draft_path}")

    if not args.hours:
        save_last_run()
        print(f"✓  עודכן last_run")


if __name__ == "__main__":
    main()
