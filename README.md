# AI News Pipeline — תיעוד תהליך

ניוזלטר חודשי של חדשות AI, מבוסס שני מקורות: RSS feeds וערוץ טלגרם.
מופעל ידנית מתוך Claude Code בפקודה `/newsletter`.

---

## מבנה תיקיות

```
AI_News/
├── pipeline/
│   ├── config/
│   │   ├── settings.json          ← הגדרות כלליות (מודל, כמות כתבות)
│   │   ├── rss_feeds.txt          ← רשימת RSS feeds למעקב
│   │   └── last_run.json          ← timestamps של ריצות אחרונות (נוצר אוטומטית)
│   └── scripts/
│       ├── run_search.py          ← סוכן RSS
│       ├── telegram_search.py     ← סוכן טלגרם
│       └── export_newsletter.py   ← ייצוא לוורד
│
└── the-system-v8/
    ├── T-tools/
    │   ├── 02-prompts/content/
    │   │   └── search_ai_news.txt ← קריטריוני סינון כתבות RSS
    │   └── output/                ← 📁 קבצי טיוטה חודשיים (קלט לוורד)
    │       ├── draft_mm-yyyy.md
    │       └── Telegram_AI_News_mm-yyyy.md
    ├── B-brain/02-my-samples/
    │   └── 01-content/sample-01.md ← דוגמה לסגנון כתיבה (Voice sample)
    ├── C-core/
    │   └── voice-dna.md            ← כללי הסגנון (Voice DNA)
    └── O-output/                   ← 📁 קובץ Word סופי
        └── Newsletter_mm-yyyy.docx
```

---

## תהליך העבודה (Workflow)

```
[RSS Feeds]          [טלגרם: DT_Spotlight]
     │                        │
     ▼                        ▼
run_search.py         telegram_search.py
     │                        │
     │  סינון לפי last_run     │  סינון: last_run + חברה + קישור מקור
     │  סיכום בעברית (Claude)  │  סיכום בעברית (Claude) — עד 3 משפטים
     │                        │
     ▼                        ▼
draft_mm-yyyy.md     Telegram_AI_News_mm-yyyy.md
     │  (T-tools/output)       │  (T-tools/output)
     │                        │
     └──────── עריכה ידנית ────┘
                    │
                    ▼
           export_newsletter.py
                    │
                    ▼
         Newsletter_mm-yyyy.docx
              (O-output)
```

---

## קבצי קלט

| קובץ | נתיב | תפקיד |
|------|-------|--------|
| `settings.json` | `pipeline/config/` | מודל Claude, כמות כתבות לריצה |
| `rss_feeds.txt` | `pipeline/config/` | רשימת RSS feeds (שורה = feed) |
| `search_ai_news.txt` | `T-tools/02-prompts/content/` | קריטריוני בחירת כתבות ל-Claude |
| `voice-dna.md` | `C-core/` | כללי הסגנון של הניוזלטר |
| `sample-01.md` | `B-brain/02-my-samples/01-content/` | דוגמת כתיבה לחיקוי |

---

## קבצי ביניים

| קובץ | נתיב | תפקיד |
|------|-------|--------|
| `last_run.json` | `pipeline/config/` | שמירת timestamps (RSS + טלגרם) — נוצר אוטומטית |
| `draft_mm-yyyy.md` | `T-tools/output/` | טיוטת כתבות RSS — מצטבר חודשי |
| `Telegram_AI_News_mm-yyyy.md` | `T-tools/output/` | טיוטת חדשות טלגרם — מצטבר חודשי |

> **הערה:** קבצי הטיוטה מצטברים — כל ריצה **מוסיפה** תוכן חדש לאותו קובץ חודשי.
> ב-1 לחודש נוצרים קבצים חדשים אוטומטית.

---

## קובץ פלט

| קובץ | נתיב | תפקיד |
|------|-------|--------|
| `Newsletter_mm-yyyy.docx` | `O-output/` | ניוזלטר מוכן — RSS + טלגרם, מעוצב |

**עיצוב הוורד:** גופן Tahoma 12, כותרות מודגשות בצבע #C00000, טקסט בצבע #3D3081, יישור RTL.

---

## הסוכנים (Agents)

### 1. `run_search.py` — סוכן RSS
**מה הוא עושה:**
- סורק את כל ה-RSS feeds ב-`rss_feeds.txt`
- מסנן כתבות שפורסמו **אחרי** ה-`rss_last_run` timestamp
- מדלג על כתבות שכבר מופיעות בטיוטה (מניעת כפילויות)
- שולח ל-Claude לבחירה, תרגום וכתיבה בעברית
- מצרף לטיוטה החודשית (`draft_mm-yyyy.md`)
- מעדכן `rss_last_run` ב-`last_run.json`

**מתי רץ:** בכל הפעלת `/newsletter run`

**פקודות:**
```bash
# ריצה רגילה (מ-last_run)
python run_search.py

# עקיפת last_run — 48 שעות אחורה (לבדיקה)
python run_search.py --hours 48

# שינוי כמות כתבות
python run_search.py --count 10
```

---

### 2. `telegram_search.py` — סוכן טלגרם
**מה הוא עושה:**
- גורד את ערוץ `DT_Spotlight` הציבורי (https://t.me/s/DT_Spotlight)
- מסנן פוסטים שפורסמו **אחרי** ה-`telegram_last_run` timestamp
- מסנן סיכומי שבוע ופוסטים ללא קישור מקור אמיתי
- מסווג לפי חברה: OpenAI / Google / Anthropic / Microsoft
- שולח ל-Claude לסיכום בעברית (עד 3 משפטים לכל פוסט)
- מצרף לטיוטה החודשית (`Telegram_AI_News_mm-yyyy.md`)
- מעדכן `telegram_last_run` ב-`last_run.json`

**מתי רץ:** בכל הפעלת `/newsletter run`

**פקודות:**
```bash
# ריצה רגילה (מ-last_run)
python telegram_search.py

# מצב בדיקה — N הודעות אחרונות, ללא עדכון last_run
python telegram_search.py --test 30
```

---

### 3. `export_newsletter.py` — סוכן ייצוא
**מה הוא עושה:**
- קורא את `draft_mm-yyyy.md` (חדשות RSS)
- קורא את `Telegram_AI_News_mm-yyyy.md` (חדשות טלגרם)
- ממיר Markdown לעיצוב Word (Tahoma, RTL, צבעים)
- שומר `Newsletter_mm-yyyy.docx` ב-`O-output/`

**מתי רץ:** בהפעלת `/newsletter export` — **אחרי** עריכת קבצי הטיוטה

**פקודות:**
```bash
# ייצוא החודש הנוכחי
python export_newsletter.py

# ייצוא חודש ספציפי
python export_newsletter.py --month 02 --year 2026
```

---

## פקודות `/newsletter`

### `/newsletter run` — הרצת pipeline
מריץ RSS + טלגרם ברצף. כתבות חדשות בלבד (מ-last_run).

**פלט:**
- `T-tools/output/draft_mm-yyyy.md` ← כתבות RSS לעריכה
- `T-tools/output/Telegram_AI_News_mm-yyyy.md` ← חדשות טלגרם לעריכה

**לאחר הריצה:** פתחי את שני הקבצים, ערכי לפי הצורך, ואז הריצי `/newsletter export`.

---

### `/newsletter export` — ייצוא לוורד
ממזג את שני קבצי הטיוטה לקובץ Word מוכן לשליחה.

**פלט:** `O-output/Newsletter_mm-yyyy.docx`

---

## הגדרות (`settings.json`)

```json
{
  "model": "claude-opus-4-6",       // מודל Claude לשימוש
  "articles_per_run": 5,            // כמה כתבות RSS לבחור בכל ריצה
  "draft_deadline_day": 27          // עד יום כמה להוסיף כתבות (לתזכורת)
}
```

---

## מחזור חודשי

| תאריך | פעולה |
|--------|--------|
| כל יום שבוח | `/newsletter run` — הוספת חדשות חדשות לטיוטות |
| לפני סוף חודש | עריכת `draft_mm-yyyy.md` ו-`Telegram_AI_News_mm-yyyy.md` |
| סוף חודש | `/newsletter export` — ייצוא לוורד סופי |
| 1 לחודש | קובץ חדש נפתח אוטומטית בריצה הבאה |

---

## דרישות מערכת

```bash
pip install feedparser requests beautifulsoup4 python-docx
```

אימות: Claude Code מחובר (`CLAUDE_CODE_OAUTH_TOKEN` מוגדר, או `ANTHROPIC_API_KEY`)
