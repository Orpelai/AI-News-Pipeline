"""
עוטף לריצות המתוזמנות: מריץ סקריפט, מעביר את הפלט שלו ללוג כרגיל,
ואם הריצה נכשלה מכל סיבה שהיא — שולח מייל התראה לכתובת העסקית.

שימוש (מתוך קובצי ה-bat):
  python run_with_alert.py "RSS" run_search.py --hours 120
  python run_with_alert.py "טלגרם" telegram_search.py

מה נחשב כישלון:
  - הסקריפט יצא עם קוד שגיאה (לא 0), קרס (Traceback) או נתקע מעבר לזמן המותר.
  - הסקריפט הדפיס שורת ERROR או שורת אזהרה (⚠). הסקריפטים ממשיכים לרוץ ויוצאים
    עם 0 גם כשההתחברות ל-Claude פגה או שהערוץ לא נגיש, ולכן בודקים גם את הפלט.
    חריג אחד: "מנסה שוב עם ברירת המחדל" — אם גם הניסיון השני נכשל, תודפס שורה נוספת.

השליחה דרך Amazon SES (SMTP), עם הפרטים שכבר שמורים בפרויקט Smoove-Clone.
"""

import os
import smtplib
import ssl
import subprocess
import sys
import threading
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from html import escape
from pathlib import Path

ALERT_TO = "orpelach@gmail.com"
ALERT_SUBJECT = "ריצת AI-News נכשלה"
SES_ENV_FILE = Path(r"C:\Users\Or\Dropbox\Claude-Code\Claude-Projects\Smoove-Clone\.env")
TIMEOUT_MINUTES = 45
TAIL_LINES = 40

# שורות אזהרה שאינן כישלון בפני עצמן
BENIGN_MARKERS = ("מנסה שוב עם ברירת המחדל",)


def out(text: str) -> None:
    """כותב ללוג (stdout) ב-UTF-8 בלי תלות בקידוד של Windows."""
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def run_child(script: str, args: list) -> tuple:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(
        [sys.executable, script, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
    )
    timed_out = threading.Event()

    def kill():
        timed_out.set()
        proc.kill()

    timer = threading.Timer(TIMEOUT_MINUTES * 60, kill)
    timer.start()
    lines = []
    try:
        for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace")
            out(line)
            lines.append(line.rstrip("\r\n"))
        proc.wait()
    finally:
        timer.cancel()
    return proc.returncode, lines, timed_out.is_set()


def find_failures(code: int, lines: list, timed_out: bool) -> list:
    reasons = []
    if timed_out:
        reasons.append(f"הריצה נתקעה ונעצרה אחרי {TIMEOUT_MINUTES} דקות.")
    elif code != 0:
        reasons.append(f"הסקריפט הסתיים עם קוד שגיאה {code}.")

    if any(l.startswith("Traceback") for l in lines):
        reasons.append("הסקריפט קרס (Traceback). פרטי השגיאה בשורות האחרונות למטה.")

    for l in lines:
        s = l.strip()
        if s.startswith("ERROR") or s.startswith("⚠"):
            if any(b in s for b in BENIGN_MARKERS):
                continue
            if s not in reasons:
                reasons.append(s)

    # הודעות ההתחברות מגיעות לפעמים בשורה נפרדת, בלי סימן
    for l in lines:
        s = l.strip()
        if ("Failed to authenticate" in s or "API Error" in s) and s not in reasons:
            reasons.append(s)
    return reasons


def load_env(path: Path) -> dict:
    data = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def send_alert(label: str, script: str, reasons: list, tail: list) -> None:
    cfg = load_env(SES_ENV_FILE)
    when = datetime.now().strftime("%d.%m.%Y %H:%M")

    text = (
        f"ריצת {label} של AI-News נכשלה.\n\n"
        f"מתי: {when}\n"
        f"סקריפט: {script}\n\n"
        "סיבת הכישלון:\n" + "\n".join(f"- {r}" for r in reasons) + "\n\n"
        f"{len(tail)} השורות האחרונות בפלט:\n" + "\n".join(tail) + "\n\n"
        r"הלוג המלא: C:\Users\Or\Dropbox\Claude-Code\Claude-Projects\AI_News\pipeline\run.log"
    )
    html = (
        '<div dir="rtl" style="text-align:right;font-family:Arial,sans-serif">'
        f"<p><b>ריצת {escape(label)} של AI-News נכשלה.</b></p>"
        f"<p>מתי: {escape(when)}<br>סקריפט: {escape(script)}</p>"
        "<p><b>סיבת הכישלון:</b></p><ul>"
        + "".join(f"<li>{escape(r)}</li>" for r in reasons)
        + "</ul>"
        f"<p><b>{len(tail)} השורות האחרונות בפלט:</b></p>"
        '<pre dir="auto" style="background:#f4f4f4;padding:8px;white-space:pre-wrap">'
        + escape("\n".join(tail))
        + "</pre>"
        r"<p>הלוג המלא: C:\Users\Or\Dropbox\Claude-Code\Claude-Projects\AI_News\pipeline\run.log</p>"
        "</div>"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = ALERT_SUBJECT
    msg["From"] = formataddr((cfg.get("SENDER_NAME", "AI-News"), cfg["SENDER_EMAIL"]))
    msg["To"] = ALERT_TO
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    host = cfg.get("SES_SMTP_HOST", "email-smtp.eu-central-1.amazonaws.com")
    port = int(cfg.get("SES_SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as server:
        server.starttls(context=ssl.create_default_context())
        server.login(cfg["SES_SMTP_USER"], cfg["SES_SMTP_PASSWORD"])
        server.sendmail(cfg["SENDER_EMAIL"], [ALERT_TO], msg.as_string())


def main() -> int:
    if len(sys.argv) < 3:
        out("שימוש: run_with_alert.py <שם הריצה> <סקריפט.py> [ארגומנטים...]\n")
        return 2
    label, script, args = sys.argv[1], sys.argv[2], sys.argv[3:]

    try:
        code, lines, timed_out = run_child(script, args)
        reasons = find_failures(code, lines, timed_out)
    except Exception as e:  # העוטף עצמו נכשל (למשל הסקריפט לא נמצא)
        code, lines, reasons = 1, [], [f"לא ניתן היה להריץ את הסקריפט: {e!r}"]

    if not reasons:
        return code

    out(f"\n✗  הריצה נכשלה ({len(reasons)} סיבות) — שולח התראה ל-{ALERT_TO}\n")
    try:
        send_alert(label, script, reasons, lines[-TAIL_LINES:])
        out("✓  התראת כישלון נשלחה במייל\n")
    except Exception as e:
        out(f"ERROR: שליחת התראת הכישלון במייל נכשלה: {e!r}\n")
    return code or 1


if __name__ == "__main__":
    sys.exit(main())
