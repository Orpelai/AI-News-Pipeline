# AI News Pipeline

מנגנון אוטומטי לאיסוף, סינון ועיבוד כתבות AI לניוזלטר החודשי.

---

## מבנה תיקיות

```
pipeline/
├── config/
│   ├── settings.json        ← הגדרות (שעות אחורה, כמות כתבות, מודל)
│   └── rss_feeds.txt        ← רשימת RSS feeds לחיפוש
├── scripts/
│   ├── run_search.py        ← מאחזר כתבות ומסנן דרך Claude
│   └── approve.py           ← מעביר כתבות מאושרות לטיוטה
├── inbox/
│   └── inbox_YYYY-MM.md    ← כתבות שנמצאו (מצטבר לכל החודש)
├── draft/
│   └── draft_YYYY-MM.md    ← כתבות שאישרת (הטיוטה החודשית)
├── learning/
│   └── learning_log.md      ← רשומות של מה אושר/נדחה (ללמידת AI)
├── archive/                 ← גרסאות סופיות AI_News_mm-yyyy.docx
├── run_pipeline.bat         ← הרצה ידנית (תפריט)
└── setup_scheduler.ps1      ← הגדרת Windows Task Scheduler
```

---

## התקנה ראשונית

### 1. התקן תלויות Python
```bash
pip install feedparser anthropic
```

### 2. הגדר API Key
```bash
# Windows — System Environment Variables
setx ANTHROPIC_API_KEY "your-key-here"
# אחרי זה פתח מחדש את ה-terminal
```

### 3. הגדר הרצה יומית אוטומטית
```powershell
# הרץ PowerShell כ-Administrator:
.\setup_scheduler.ps1
```

---

## שימוש יומי

### הרצה ידנית (בדיקות / הרצה נוספת)
```
לחץ פעמיים על run_pipeline.bat
```
או מה-terminal:
```bash
# ברירת מחדל (מ-settings.json)
python scripts/run_search.py

# בדיקה — 6 שעות אחורה
python scripts/run_search.py --hours 6

# חיפוש רחב — 48 שעות
python scripts/run_search.py --hours 48 --count 10
```

### אישור כתבות
1. פתח `inbox/inbox_YYYY-MM.md`
2. שנה `[ ]` → `[x]` לכתבות שמעניינות אותך
3. שנה `[ ]` → `[~]` לכתבות שדחית (עוזר ללמידה)
4. הרץ:
```bash
python scripts/approve.py
```

הכתבות יועברו אוטומטית ל-`draft/draft_YYYY-MM.md`.

---

## תהליך חודשי

| תאריך | פעולה |
|-------|--------|
| כל יום 08:00 | `run_search.py` רץ אוטומטית |
| כשמתחשק לך | פתח inbox, אשר/דחה, הרץ `approve.py` |
| 27 לחודש | הטיוטה מוכנה — המר ל-docx |
| 1 לחודש הבא | inbox ודראפט חדשים נוצרים אוטומטית |

---

## שיפור ה-AI לאורך זמן (Close The Loop)

בסוף כל חודש, הדבק ב-Claude Code:

```
קרא את הקבצים:
1. pipeline/learning/learning_log.md
2. the-system-v8/T-tools/02-prompts/content/search_ai_news.txt

נתח מה אושר ומה נדחה, ומה צריך לשנות בפרומפט החיפוש.
```

---

## פרמטרים מרכזיים (settings.json)

| פרמטר | ברירת מחדל | הסבר |
|--------|------------|-------|
| `hours_back` | 24 | כמה שעות אחורה לחפש |
| `articles_per_run` | 5 | כמה כתבות לבחור בכל ריצה |
| `model` | claude-opus-4-6 | מודל Claude לשימוש |

לעבור לחיפוש שבועי: שנה `hours_back` ל-`168` ו-`articles_per_run` ל-`15`.
