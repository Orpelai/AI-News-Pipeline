#!/usr/bin/env python3
"""
Telegram AI News Pipeline — telegram_search.py
===============================================
גורד את ערוץ DT_Spotlight הציבורי מטלגרם,
מסנן חדשות של OpenAI / Google / Anthropic / Microsoft,
ומסכם כל פוסט עד 3 משפטים בעברית.

שימוש:
  python telegram_search.py                  # רגיל — מ-last_run
  python telegram_search.py --test 30        # בדיקה — 30 הודעות אחרונות

דרישות:
  pip install requests beautifulsoup4 anthropic
  משתנה סביבה: ANTHROPIC_API_KEY
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ─── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR      = Path("C:/Claude_Code_Projects/Brain_Workshop/AI_News")
PIPELINE_DIR  = BASE_DIR / "pipeline"
CONFIG_DIR    = PIPELINE_DIR / "config"
OUTPUT_DIR    = BASE_DIR / "the-system-v8" / "T-tools" / "output"
LAST_RUN_FILE = CONFIG_DIR / "last_run.json"

SETTINGS_FILE = CONFIG_DIR / "settings.json"

TELEGRAM_CHANNEL = "DT_Spotlight"
TELEGRAM_URL     = f"https://t.me/s/{TELEGRAM_CHANNEL}"

COMPANIES = ["OpenAI", "Google", "Anthropic", "Microsoft"]
COMPANY_ALIASES = {
    "OpenAI":    ["openai", "open ai", "chatgpt", "gpt-4", "gpt-5", "sora", "o1", "o3"],
    "Google":    ["google", "gemini", "deepmind", "bard", "vertex"],
    "Anthropic": ["anthropic", "claude"],
    "Microsoft": ["microsoft", "copilot", "azure", "bing ai", "phi-"],
}

COMPANY_LABELS = {
    "OpenAI":    "חידושים של Open AI",
    "Google":    "חידושים של Google",
    "Anthropic": "חידושים של Anthropic",
    "Microsoft": "חידושים של Microsoft",
}


# ─── Last Run ──────────────────────────────────────────────────────────────────
def load_last_run() -> datetime:
    if LAST_RUN_FILE.exists():
        data = json.loads(LAST_RUN_FILE.read_text(encoding="utf-8"))
        ts = data.get("telegram_last_run")
        if ts:
            return datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
    # ברירת מחדל — 24 שעות אחורה
    from datetime import timedelta
    return datetime.now(timezone.utc) - timedelta(hours=24)


def save_last_run():
    data = {}
    if LAST_RUN_FILE.exists():
        data = json.loads(LAST_RUN_FILE.read_text(encoding="utf-8"))
    data["telegram_last_run"] = datetime.now(timezone.utc).isoformat()
    LAST_RUN_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ─── Scraping ──────────────────────────────────────────────────────────────────
def scrape_channel(limit: int = None) -> list:
    """
    גורד פוסטים מהערוץ הציבורי של טלגרם.
    מחזיר רשימה של dict: {text, date, links, raw_html}
    """
    try:
        import requests
        from bs4 import BeautifulSoup
    except ImportError:
        print("ERROR: חסרות תלויות. הרץ: pip install requests beautifulsoup4", file=sys.stderr)
        sys.exit(1)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }

    try:
        resp = requests.get(TELEGRAM_URL, headers=headers, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"ERROR: לא ניתן לגשת לערוץ: {e}", file=sys.stderr)
        sys.exit(1)

    soup = BeautifulSoup(resp.text, "html.parser")
    message_divs = soup.find_all("div", class_="tgme_widget_message")

    posts = []
    for div in message_divs:
        # ── טקסט ──
        text_el = div.find(class_="tgme_widget_message_text")
        text = text_el.get_text(separator=" ", strip=True) if text_el else ""
        if not text:
            continue

        # ── תאריך ──
        time_el = div.find("time")
        if time_el and time_el.get("datetime"):
            try:
                post_dt = datetime.fromisoformat(
                    time_el["datetime"].replace("Z", "+00:00")
                )
            except ValueError:
                post_dt = None
        else:
            post_dt = None

        # ── קישורי מקור אמיתיים בלבד (לא t.me / whatsapp / telegram) ──
        SKIP_DOMAINS = ("t.me", "telegram.me", "whatsapp.com", "wa.me")
        links = []
        if text_el:
            for a in text_el.find_all("a", href=True):
                href = a["href"]
                if href.startswith("http") and not any(d in href for d in SKIP_DOMAINS):
                    links.append(href)

        # קישור לפוסט עצמו
        post_link_el = div.find("a", class_="tgme_widget_message_date")
        post_link = post_link_el["href"] if post_link_el else ""

        posts.append({
            "text":      text,
            "date":      post_dt,
            "links":     links,
            "post_link": post_link,
        })

    # החדשים קודם
    posts.reverse()

    if limit:
        posts = posts[:limit]

    return posts


# ─── Weekly Summary Filter ─────────────────────────────────────────────────────
WEEKLY_SUMMARY_PATTERNS = [
    r"סיכום שבוע", r"סיכום ה?שבוע", r"שבוע עמוס",
    r"weekly (recap|roundup|summary|digest|news|update)",
    r"week in (ai|review|tech)",
    r"this week in",
    r"week\s*#?\d+",
]

def is_weekly_summary(text: str) -> bool:
    """מחזיר True אם הפוסט הוא סיכום שבועי."""
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in WEEKLY_SUMMARY_PATTERNS)


# ─── Company Classification ────────────────────────────────────────────────────
def classify_company(text: str) -> list:
    """מחזיר רשימת חברות שמוזכרות בפוסט."""
    text_lower = text.lower()
    found = []
    for company, aliases in COMPANY_ALIASES.items():
        if any(alias in text_lower for alias in aliases):
            found.append(company)
    return found


# ─── Claude Summarization ──────────────────────────────────────────────────────
def call_claude_cli(prompt: str) -> str:
    """קורא ל-claude CLI כ-subprocess דרך stdin — משתמש באימות הקיים של Claude Code."""
    import subprocess

    result = subprocess.run(
        ["claude", "--print"],
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )
    if result.returncode != 0:
        print(f"⚠  Claude CLI שגיאה: {result.stderr[:200]}", file=sys.stderr)
    return result.stdout.strip()


def summarize_posts_with_claude(posts_by_company: dict, model: str) -> dict:
    """
    שולח ל-Claude את כל הפוסטים לסיכום בעברית.
    מחזיר dict: {company: [{summary, source_url}]}
    """
    api_key     = os.environ.get("ANTHROPIC_API_KEY", "")
    oauth_token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")

    # בחר client
    use_cli = False
    client  = None

    if api_key:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=api_key)
        except ImportError:
            use_cli = True
    elif oauth_token:
        use_cli = True  # OAuth לא עובד ב-SDK ישירות — נשתמש ב-CLI
    else:
        print("ERROR: לא נמצא ANTHROPIC_API_KEY. הגדר אותו או וודא ש-Claude Code מחובר.",
              file=sys.stderr)
        sys.exit(1)

    results = {}

    for company, posts in posts_by_company.items():
        if not posts:
            continue

        # רק פוסטים עם קישור מקור אמיתי
        posts_with_source = [p for p in posts if p["links"]]
        if not posts_with_source:
            results[company] = []
            continue

        posts_text = ""
        for i, p in enumerate(posts_with_source, 1):
            posts_text += (
                f"\n[{i}]\n"
                f"טקסט: {p['text']}\n"
                f"קישור מקור: {p['links'][0]}\n"
            )

        prompt = f"""אתה עורך ניוזלטר AI ישראלי. קיבלת {len(posts_with_source)} פוסטים מטלגרם על {company}.

## המשימה:
לכל פוסט:
1. כתוב סיכום של עד 3 משפטים בעברית — **לא להעתיק**, לנסח מחדש במילים שלך
2. הסיכום צריך להיות ברור, ישיר, בסגנון שיחתי
3. השתמש תמיד בקישור המקור שסופק — אסור להמציא קישורים

## פורמט פלט — חזור בדיוק:

###START_POST###
summary: [הסיכום בעברית — עד 3 משפטים]
source: [URL מלא — בדיוק כפי שסופק]
###END_POST###

## הפוסטים:
{posts_text}"""

        if use_cli:
            raw = call_claude_cli(prompt)
        else:
            response = client.messages.create(
                model=model,
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}]
            )
            raw = response.content[0].text

        parsed = []
        blocks = re.findall(
            r"###START_POST###\s*summary:\s*(.*?)\s*source:\s*(https?://\S+)\s*###END_POST###",
            raw,
            re.DOTALL,
        )
        for summary, source in blocks:
            parsed.append({
                "summary": summary.strip(),
                "source":  source.strip(),
            })

        # fallback אם הפענוח נכשל — שמור את הפלט הגולמי
        if not parsed and raw:
            print(f"⚠  פענוח תגובת Claude נכשל עבור {company}. פלט גולמי:\n{raw[:300]}",
                  file=sys.stderr)

        results[company] = parsed

    return results


# ─── Output ────────────────────────────────────────────────────────────────────
def get_output_path() -> Path:
    now = datetime.now()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / f"Telegram_AI_News_{now.month:02d}-{now.year}.md"


def build_output(summaries: dict, total_scraped: int, filtered: int) -> str:
    now = datetime.now()
    month_label = now.strftime("%m/%Y")

    lines = [
        f"# חדשות AI מטלגרם — {month_label}",
        "",
        f"<!-- run: {now.strftime('%Y-%m-%d %H:%M')} | "
        f"נסרקו: {total_scraped} פוסטים | רלוונטיים: {filtered} -->",
        "",
    ]

    found_any = False
    for company in COMPANIES:
        items = summaries.get(company, [])
        if not items:
            continue
        found_any = True
        lines += ["---", f"## {COMPANY_LABELS[company]}", ""]
        for item in items:
            lines += [
                f"- {item['summary']}  ",
                f"  [🔗 מקור]({item['source']})",
                "",
            ]

    if not found_any:
        lines.append("_לא נמצאו פוסטים רלוונטיים בריצה זו._")

    return "\n".join(lines)


def append_to_output(content: str, output_path: Path):
    if not output_path.exists():
        output_path.write_text(content + "\n", encoding="utf-8")
    else:
        with open(output_path, "a", encoding="utf-8") as f:
            f.write("\n\n" + content + "\n")


# ─── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Telegram AI News Pipeline")
    parser.add_argument("--test", type=int, metavar="N",
                        help="מצב בדיקה — N הודעות אחרונות ללא סינון תאריך")
    args = parser.parse_args()

    settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    model    = settings.get("model", "claude-opus-4-6")

    # ── סריקה ──
    if args.test:
        print(f"🧪 מצב בדיקה — {args.test} הודעות אחרונות (ללא סינון תאריך)")
        posts = scrape_channel(limit=args.test)
    else:
        last_run = load_last_run()
        print(f"⏳ סורק פוסטים מאז: {last_run.strftime('%Y-%m-%d %H:%M UTC')}")
        all_posts = scrape_channel()
        posts = [p for p in all_posts if p["date"] and p["date"] > last_run]

    print(f"✓  נסרקו {len(posts)} פוסטים")

    if not posts:
        print("ℹ  לא נמצאו פוסטים חדשים.")
        if not args.test:
            save_last_run()
        return

    # ── סינון: סיכומי שבוע + פוסטים בלי קישור מקור אמיתי ──
    posts_by_company = {c: [] for c in COMPANIES}
    skipped = 0
    skipped_weekly = 0
    skipped_no_source = 0
    for p in posts:
        if is_weekly_summary(p["text"]):
            skipped_weekly += 1
            continue
        if not p["links"]:
            skipped_no_source += 1
            continue
        companies = classify_company(p["text"])
        if not companies:
            skipped += 1
            continue
        for c in companies:
            posts_by_company[c].append(p)

    if skipped_weekly:
        print(f"   דולגו (סיכום שבועי): {skipped_weekly}")

    relevant = sum(len(v) for v in posts_by_company.values())
    print(f"   רלוונטיים לחברות: {relevant} | ללא מקור: {skipped_no_source} | אחר: {skipped}")

    for c, items in posts_by_company.items():
        if items:
            print(f"   {COMPANY_LABELS[c]}: {len(items)} פוסטים")

    if relevant == 0:
        print("ℹ  לא נמצאו פוסטים רלוונטיים לחברות המעקב.")
        if not args.test:
            save_last_run()
        return

    # ── סיכום עם Claude ──
    print(f"\n✍  שולח ל-Claude לסיכום בעברית...")
    summaries = summarize_posts_with_claude(posts_by_company, model)

    # ── שמירה ──
    output = build_output(summaries, len(posts), relevant)
    output_path = get_output_path()
    append_to_output(output, output_path)

    print(f"\n✓  נשמר ב: {output_path}")

    if not args.test:
        save_last_run()
        print(f"✓  עודכן last_run")
    else:
        print("ℹ  מצב בדיקה — last_run לא עודכן")

    # ── תצוגה מקדימה ──
    print("\n" + "─" * 50)
    print(output)
    print("─" * 50)


if __name__ == "__main__":
    main()
