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
from datetime import datetime, timedelta, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ─── Load .env ─────────────────────────────────────────────────────────────────
_ENV_FILE = Path("C:/Users/Or/Dropbox/Claude-Code/Claude-Projects/AI_News/Tools/.env")
if _ENV_FILE.exists():
    for _line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

# ─── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR      = Path("C:/Users/Or/Dropbox/Claude-Code/Claude-Projects/AI_News")
PIPELINE_DIR  = BASE_DIR / "pipeline"
CONFIG_DIR    = PIPELINE_DIR / "config"
OUTPUT_DIR    = BASE_DIR / "Tools" / "output"
LAST_RUN_FILE = CONFIG_DIR / "last_run.json"

SETTINGS_FILE = CONFIG_DIR / "settings.json"
SAMPLE_FILE   = BASE_DIR / "Input/02-my-samples/01-content/sample-02.md"

TELEGRAM_CHANNEL = "DT_Spotlight"
TELEGRAM_URL     = f"https://t.me/s/{TELEGRAM_CHANNEL}"

COMPANIES = ["OpenAI", "Google", "Anthropic", "Microsoft"]
COMPANY_ALIASES = {
    "OpenAI":    [
        "openai", "open ai", "אופן איי", "אופן אייאיי", "אופן-איי",
        "chatgpt", "צ'אטגיפיטי", "צ'אט ג'יפיטי",
        "gpt-4", "gpt-5", "gpt4", "gpt5", "o1", "o3", "o4",
        "sora", "codex", "קודקס", "dall-e",
    ],
    "Google":    [
        "google", "גוגל",
        "gemini", "ג'מיני", "ג'מינאי",
        "gemma", "ג'מה",
        "deepmind", "דיפמיינד",
        "bard", "vertex", "lyria", "לוריה",
        "google ai", "google labs",
    ],
    "Anthropic": [
        "anthropic", "אנתרופיק",
        "claude", "קלוד",
        "claude code", "קלוד קוד",
    ],
    "Microsoft": [
        "microsoft", "מיקרוסופט", "מייקרוסופט",
        "copilot", "קופיילוט",
        "azure", "אז'ור",
        "bing ai", "phi-", "phi ",
    ],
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
def _parse_posts_from_html(html: str) -> list:
    """מפרסר HTML של Telegram ומחזיר רשימת פוסטים."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        print("ERROR: חסרות תלויות. הרץ: pip install requests beautifulsoup4", file=sys.stderr)
        sys.exit(1)

    soup = BeautifulSoup(html, "html.parser")
    message_divs = soup.find_all("div", class_="tgme_widget_message")
    SKIP_DOMAINS = ("t.me", "telegram.me", "whatsapp.com", "wa.me")

    posts = []
    for div in message_divs:
        text_el = div.find(class_="tgme_widget_message_text")
        text = text_el.get_text(separator=" ", strip=True) if text_el else ""
        if not text:
            continue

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

        # מזהה הפוסט לצורך pagination
        msg_id = None
        wrap = div.find("div", attrs={"data-post": True})
        if wrap:
            try:
                msg_id = int(wrap["data-post"].split("/")[-1])
            except (ValueError, IndexError):
                pass

        links = []
        if text_el:
            for a in text_el.find_all("a", href=True):
                href = a["href"]
                if href.startswith("http") and not any(d in href for d in SKIP_DOMAINS):
                    links.append(href)

        post_link_el = div.find("a", class_="tgme_widget_message_date")
        post_link = post_link_el["href"] if post_link_el else ""

        posts.append({
            "text":      text,
            "date":      post_dt,
            "links":     links,
            "post_link": post_link,
            "msg_id":    msg_id,
        })

    return posts


def scrape_channel(limit: int = None, since: datetime = None, max_pages: int = 5) -> list:
    """
    גורד פוסטים מהערוץ הציבורי של טלגרם.
    אם צוין since — ממשיך לדפדף אחורה עד שמגיע לתאריך המבוקש (עד max_pages דפים).
    מחזיר רשימה של dict: {text, date, links, post_link}
    """
    try:
        import requests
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

    all_posts = []
    url = TELEGRAM_URL

    for page in range(max_pages):
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
        except Exception as e:
            print(f"ERROR: לא ניתן לגשת לערוץ: {e}", file=sys.stderr)
            break

        page_posts = _parse_posts_from_html(resp.text)
        if not page_posts:
            break

        all_posts.extend(page_posts)

        # אם לא צוין since — דף אחד מספיק (מצב --test)
        if since is None:
            break

        # בדוק אם הגענו לפוסטים ישנים מספיק
        oldest = min((p["date"] for p in page_posts if p["date"]), default=None)
        if oldest and oldest <= since:
            break

        # pagination — מצא את ה-ID הנמוך ביותר בדף וקפוץ אחורה
        ids = [p["msg_id"] for p in page_posts if p["msg_id"]]
        if not ids:
            break
        before_id = min(ids)
        url = f"{TELEGRAM_URL}?before={before_id}"

    # הסר כפולות (לפי post_link)
    seen = set()
    unique = []
    for p in all_posts:
        key = p["post_link"] or p["text"][:50]
        if key not in seen:
            seen.add(key)
            unique.append(p)

    # החדשים קודם
    unique.sort(key=lambda p: p["date"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    if limit:
        unique = unique[:limit]

    return unique




# ─── Periodic Summary Filter ──────────────────────────────────────────────────
PERIODIC_SUMMARY_PATTERNS = [
    r"סיכום שבוע", r"סיכום ה?שבוע", r"שבוע עמוס",
    r"סיכום חודש", r"סיכום ה?חודש", r"חודש עמוס",
    r"weekly (recap|roundup|summary|digest|news|update)",
    r"monthly (recap|roundup|summary|digest|news|update)",
    r"week in (ai|review|tech)",
    r"month in (ai|review|tech)",
    r"this week in", r"this month in",
    r"week\s*#?\d+", r"month\s*#?\d+",
    r"ניוזלטר", r"newsletter",
]

def is_periodic_summary(text: str) -> bool:
    """מחזיר True אם הפוסט הוא סיכום שבועי/חודשי או ניוזלטר."""
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in PERIODIC_SUMMARY_PATTERNS)


# ─── Stock Market Filter ───────────────────────────────────────────────────────
STOCK_PATTERNS = [
    r"מניה", r"מניות", r"בורסה", r"שוק ההון",
    r"\bstock\b", r"\bshares?\b", r"\bnasdaq\b", r"\bnyse\b",
    r"market cap", r"שווי שוק",
    r"זינקה?\s*\d+%", r"עלתה?\s*\d+%", r"ירדה?\s*\d+%",
    r"\$[A-Z]{2,5}\b",   # ticker symbols like $MSFT $GOOGL
]

def is_stock_news(text: str) -> bool:
    """מחזיר True אם הפוסט הוא ידיעה על מניות/בורסה."""
    text_lower = text.lower()
    return any(re.search(p, text_lower) for p in STOCK_PATTERNS)


# ─── Company Classification ────────────────────────────────────────────────────
def classify_company(text: str) -> list:
    """
    מחזיר חברה אחת — זו שה-alias שלה מופיע ראשון בטקסט.
    כך פוסט על "אנתרופיק שחררה חיבור ל-מייקרוסופט" ייוחס לאנתרופיק בלבד.
    """
    text_lower = text.lower()
    earliest_pos = len(text_lower) + 1
    primary = None
    for company, aliases in COMPANY_ALIASES.items():
        for alias in aliases:
            pos = text_lower.find(alias)
            if pos != -1 and pos < earliest_pos:
                earliest_pos = pos
                primary = company
    return [primary] if primary else []


# ─── Claude Summarization ──────────────────────────────────────────────────────
def call_claude_cli(prompt: str) -> str:
    """קורא ל-claude CLI כ-subprocess דרך stdin — משתמש באימות הקיים של Claude Code."""
    import subprocess

    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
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
        timeout=180,
        env=env,
        cwd=str(Path.home()),
    )
    if result.returncode != 0:
        print(f"⚠  Claude CLI שגיאה: {result.stderr[:200]}", file=sys.stderr)
    return result.stdout.strip()


def load_sample() -> str:
    if SAMPLE_FILE.exists():
        return SAMPLE_FILE.read_text(encoding="utf-8").strip()
    return ""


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

    sample = load_sample()
    results = {}

    for company, posts in posts_by_company.items():
        if not posts:
            continue

        if not posts:
            results[company] = []
            continue

        posts_text = ""
        for i, p in enumerate(posts, 1):
            source_line = f"קישור מקור: {p['links'][0]}\n" if p["links"] else ""
            posts_text += (
                f"\n[{i}]\n"
                f"טקסט: {p['text']}\n"
                f"{source_line}"
            )

        sample_section = f"\n## דוגמאות לסגנון הסיכום הנדרש:\n{sample}\n" if sample else ""

        prompt = f"""אתה עורך ניוזלטר AI ישראלי. קיבלת {len(posts)} פוסטים מטלגרם על {company}.
{sample_section}
## כלל חשוב לפני הכל:
הפוסט חייב לעסוק ישירות ב-{company} — כלומר {company} היא הגוף שמשחרר, מפתחת, מעדכנת או מכריזה על משהו.
אם {company} מוזכרת רק להשוואה ("ביצועים ברמת X", "בדומה ל-X") — הפוסט לא רלוונטי. החזר summary ריק.

## המשימה:
לכל פוסט רלוונטי:
1. כתוב סיכום קצר בעברית - משפט אחד עד שניים, כמו בדוגמאות למעלה
2. ציין את שם הפיצ'ר/הכלי בשם המקורי (אנגלית) + הסבר קצר מה הוא עושה
3. אם יש "קישור מקור" — השתמש בו בדיוק. אם אין — השאר את שדה source ריק
4. השתמש במקף קצר "-" בלבד. אל תשתמש ב-em dash "—"

## פורמט פלט — חזור בדיוק (גם לפוסטים לא רלוונטיים):

###START_POST###
summary: [הסיכום בעברית - משפט אחד עד שניים, או ריק אם לא רלוונטי]
source: [URL מלא אם קיים, אחרת ריק]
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
            r"###START_POST###\s*summary:\s*(.*?)\s*source:\s*(.*?)\s*###END_POST###",
            raw,
            re.DOTALL,
        )
        for summary, source in blocks:
            parsed.append({
                "summary": summary.strip(),
                "source":  source.strip() if source.strip().startswith("http") else "",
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
            if item["source"]:
                lines += [
                    f"- {item['summary']}  ",
                    f"  [🔗 מקור]({item['source']})",
                    "",
                ]
            else:
                lines += [
                    f"- {item['summary']}",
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
    parser.add_argument("--days", type=int, metavar="N",
                        help="מצב בדיקה — N ימים אחרונים עם סינון timestamp (ללא עדכון last_run)")
    args = parser.parse_args()

    settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    model    = settings.get("model", "claude-opus-4-6")

    is_test_mode = bool(args.test or args.days)

    # ── סריקה ──
    if args.test:
        print(f"🧪 מצב בדיקה — {args.test} הודעות אחרונות (ללא סינון תאריך)")
        all_posts = scrape_channel(limit=args.test)
        posts = all_posts
    elif args.days:
        since = datetime.now(timezone.utc) - timedelta(days=args.days)
        print(f"🧪 מצב בדיקה — {args.days} ימים אחרונים (מאז: {since.strftime('%Y-%m-%d %H:%M UTC')})")
        all_posts = scrape_channel(since=since)
        posts = [p for p in all_posts if p["date"] and p["date"] > since]
    else:
        last_run = load_last_run()
        print(f"⏳ סורק פוסטים מאז: {last_run.strftime('%Y-%m-%d %H:%M UTC')}")
        all_posts = scrape_channel(since=last_run)
        posts = [p for p in all_posts if p["date"] and p["date"] > last_run]

    print(f"✓  נסרקו {len(posts)} פוסטים")

    if not posts:
        print("ℹ  לא נמצאו פוסטים חדשים.")
        if not is_test_mode:
            save_last_run()
        return

    # ── סינון: סיכומי שבוע/חודש ומניות ──
    posts_by_company = {c: [] for c in COMPANIES}
    skipped = 0
    skipped_weekly = 0
    skipped_stocks = 0
    for p in posts:
        if is_periodic_summary(p["text"]):
            skipped_weekly += 1
            continue
        if is_stock_news(p["text"]):
            skipped_stocks += 1
            continue
        companies = classify_company(p["text"])
        if not companies:
            skipped += 1
            continue
        for c in companies:
            posts_by_company[c].append(p)

    if skipped_weekly:
        print(f"   דולגו (סיכום תקופתי): {skipped_weekly}")
    if skipped_stocks:
        print(f"   דולגו (מניות/בורסה): {skipped_stocks}")

    relevant = sum(len(v) for v in posts_by_company.values())
    print(f"   רלוונטיים לחברות: {relevant} | אחר: {skipped}")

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

    if not is_test_mode:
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
