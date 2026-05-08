# AI News Pipeline — תיעוד תהליך

ניוזלטר חודשי של חדשות AI, מבוסס שני מקורות: RSS feeds וערוץ טלגרם.
מופעל ידנית מתוך Claude Code בפקודה `/newsletter`.

---

## מבנה תיקיות

```
AI_News/
├── Agents/
│   └── copywriter-agent.md        ← פרסונת הקופירייטר (יוצר כותרת חודשית)
│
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
├── Tools/
│   ├── 01-skills/
│   │   └── hebrew-writing-skill/  ← כללי כתיבת עברית טבעית
│   └── output/                    ← 📁 קבצי טיוטה + כותרת חודשית
│       ├── draft_mm-yyyy.md       ← כתבות RSS (מצטבר, לעריכה)
│       ├── Telegram_AI_News_mm-yyyy.md ← חדשות טלגרם (מצטבר)
│       └── headline_mm-yyyy.md   ← כותרת ראשית עברית + אנגלית (נוצר ע"י copywriter-agent)
│
├── Output/                        ← 📁 קבצי Word סופיים
│   ├── Newsletter_mm-yyyy.docx    ← עברית (RTL)
│   └── Newsletter_mm-yyyy_EN.docx ← אנגלית (LTR)
│
└── WP-Publish/                    ← 📁 תמונות hero לבלוג/וורדפרס (16:9)
    └── [topic-name].png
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
     │  (Tools/output)         │  (Tools/output)
     │                        │
     └──────── עריכה ידנית ────┘
                    │
                    ▼
         copywriter-agent (Claude)
         קורא draft + כותב כותרת
                    │
                    ▼
         headline_mm-yyyy.md
         (עברית + אנגלית)
                    │
            ┌───────┴────────┐
            ▼                ▼
   export_newsletter.py    wp-blog-image (Codex)
   (שני קבצי Word)         תמונה 16:9
            │                │
            ▼                ▼
Newsletter_mm-yyyy.docx   WP-Publish/[name].png
Newsletter_mm-yyyy_EN.docx
```

---

## קבצי קלט

| קובץ | נתיב | תפקיד |
|------|-------|--------|
| `settings.json` | `pipeline/config/` | מודל Claude, כמות כתבות לריצה |
| `rss_feeds.txt` | `pipeline/config/` | רשימת RSS feeds (שורה = feed) |
| `search_ai_news.txt` | `Tools/02-prompts/` | קריטריוני בחירת כתבות ל-Claude |
| `voice-dna.md` | `Input/Core/` | כללי הסגנון של הניוזלטר |
| `sample-01.md` | `Input/02-my-samples/01-content/` | דוגמת כתיבה לחיקוי (RSS) |
| `sample-02.md` | `Input/02-my-samples/01-content/` | דוגמת כתיבה לחיקוי (טלגרם) |

---

## קבצי ביניים

| קובץ | נתיב | תפקיד |
|------|-------|--------|
| `last_run.json` | `pipeline/config/` | timestamps — נוצר אוטומטית |
| `draft_mm-yyyy.md` | `Tools/output/` | טיוטת כתבות RSS — **מצטבר**, לעולם לא לדרוס |
| `Telegram_AI_News_mm-yyyy.md` | `Tools/output/` | טיוטת חדשות טלגרם — **מצטבר** |
| `headline_mm-yyyy.md` | `Tools/output/` | כותרת ראשית — נוצר ע"י copywriter-agent בתוך `/newsletter export` |

> **כלל קריטי:** קבצי טיוטה מצטברים — כל ריצה **מוסיפה** תוכן. לעולם לא `write`, רק `append`.

---

## קבצי פלט

| קובץ | נתיב | תפקיד |
|------|-------|--------|
| `Newsletter_mm-yyyy.docx` | `Output/` | ניוזלטר עברי מוכן לשליחה |
| `Newsletter_mm-yyyy_EN.docx` | `Output/` | ניוזלטר אנגלי מוכן לשליחה |
| `[topic].png` | `WP-Publish/` | תמונת hero 16:9 לבלוג/וורדפרס |

**עיצוב הוורד:** גופן Tahoma 12, כותרות מודגשות בצבע #C00000, טקסט בצבע #3D3081, יישור RTL.

---

## הסוכנים (Agents)

### 1. `run_search.py` — סוכן RSS
- סורק RSS feeds, מסנן לפי `last_run`, כותב בעברית, מצרף ל-`draft_mm-yyyy.md`

```bash
python run_search.py              # ריצה רגילה
python run_search.py --hours 48   # 48 שעות אחורה (לבדיקה)
python run_search.py --count 10   # שינוי כמות כתבות
```

---

### 2. `telegram_search.py` — סוכן טלגרם
- גורד `DT_Spotlight`, מסנן לפי חברה (OpenAI/Google/Anthropic/Microsoft), מצרף ל-`Telegram_AI_News_mm-yyyy.md`

```bash
python telegram_search.py           # ריצה רגילה
python telegram_search.py --test 30 # 30 הודעות אחרונות, ללא עדכון last_run
```

---

### 3. `export_newsletter.py` — סוכן ייצוא
- קורא `headline_mm-yyyy.md` לכותרת מותאמת (fallback: `ניוזלטר AI, mm/yyyy`)
- ממיר draft + טלגרם לשני קבצי Word (עברית + אנגלית)
- מתרגם לאנגלית דרך Claude API

```bash
python export_newsletter.py                      # החודש הנוכחי
python export_newsletter.py --month 04 --year 2026
```

---

### 4. `copywriter-agent` — יוצר כותרת (Agents/copywriter-agent.md)
פרסונת Claude שפועלת בתוך `/newsletter export`:
- קורא `draft_mm-yyyy.md` (RSS בלבד)
- מסנן כתבות מאושרות (לא `[~]`)
- כותב כותרת ראשית בעברית (עד 5 מילים, פועל חזק, ללא em dash)
- מתרגם לאנגלית
- שומר ל-`headline_mm-yyyy.md`

---

### 5. `wp-blog-image` (Codex Skill)
סקיל ב-Codex (`~/.codex/skills/wp-blog-image/`) שמפיק תמונת hero 16:9 לוורדפרס:
- ללא טקסט בתמונה
- סגנון editorial, photorealistic, cinematic
- שומר ל-`WP-Publish/[name].png`

הרצה דרך Codex CLI:
```bash
cd AI_News && codex exec "use the wp-blog-image skill to create a 16:9 image for: [כותרת]. Save to WP-Publish/"
```

---

## פקודות `/newsletter`

### `/newsletter run`
מריץ RSS + טלגרם. מצרף לטיוטות החודשיות.

### `/newsletter export`
**שלב 1:** copywriter-agent קורא את הטיוטה ויוצר `headline_mm-yyyy.md`
**שלב 2:** `python export_newsletter.py` — יוצר שני קבצי Word עם הכותרת החדשה

לאחר הייצוא — הרץ `wp-blog-image` (Codex) לתמונת hero.

---

## כללי כתיבת כותרות (learned from feedback)

- **מקסימום 5 מילים**
- לא להתחיל ב: "AI", "מדענים", "חוקרים", "חברה X", "מחקר חדש"
- פועל חזק או צירוף דרמטי
- ללא em dash (—) — שימוש ב-`,` או `-`
- דוגמאות טובות: "ChatGPT על ספסל הנאשמים" / "השכפול הדיגיטלי של עובדים" / "מלחמת התודעה"

---

## מחזור חודשי

| תאריך | פעולה |
|--------|--------|
| כל יום שבוע | `/newsletter run` — הוספת חדשות חדשות לטיוטות |
| לפני סוף חודש | עריכת `draft_mm-yyyy.md` + `Telegram_AI_News_mm-yyyy.md` (אישור `[x]` / דחייה `[~]`) |
| סוף חודש | `/newsletter export` — copywriter-agent יוצר כותרת, Python יוצר Word |
| סוף חודש | הרצת `wp-blog-image` — תמונת hero לכותרת שנבחרה |
| 1 לחודש | קובץ חדש נפתח אוטומטית בריצה הבאה |

---

## דרישות מערכת

```bash
# Python packages
pip install feedparser requests beautifulsoup4 python-docx

# Codex CLI (לתמונות WP)
npm install -g @openai/codex
```

אימות: Claude Code מחובר (`ANTHROPIC_API_KEY` מוגדר)
