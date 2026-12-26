@echo off
cd /d "C:\Users\Or\Dropbox\Claude-Code\Claude-Projects\AI_News\pipeline\scripts"
set "LOG=C:\Users\Or\Dropbox\Claude-Code\Claude-Projects\AI_News\pipeline\run.log"
echo ===================================================================== >> "%LOG%"
echo ===== run_search %DATE% %TIME% ===== >> "%LOG%"
"C:\Users\Or\AppData\Local\Programs\Python\Python312\python.exe" run_with_alert.py "RSS" run_search.py --hours 120 >> "%LOG%" 2>&1
echo ===== telegram_search %DATE% %TIME% ===== >> "%LOG%"
"C:\Users\Or\AppData\Local\Programs\Python\Python312\python.exe" run_with_alert.py "Telegram" telegram_search.py >> "%LOG%" 2>&1
