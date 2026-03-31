@echo off
:: AI News Pipeline — הרצה ידנית
:: ================================
:: לחץ פעמיים על הקובץ הזה, או הרץ מה-terminal

setlocal

set SCRIPTS_DIR=%~dp0scripts
set PYTHON=python

:: ─── תפריט ───────────────────────────────────────────────────────────────────
echo.
echo  ╔══════════════════════════════════════════╗
echo  ║        AI News Pipeline                  ║
echo  ╚══════════════════════════════════════════╝
echo.
echo  [1] הרץ חיפוש רגיל (ברירת מחדל מ-settings.json)
echo  [2] הרץ חיפוש — 6 שעות אחורה (בדיקה)
echo  [3] הרץ חיפוש — 48 שעות אחורה
echo  [4] הרץ חיפוש שבועי (168 שעות)
echo  [5] העבר כתבות מאושרות לטיוטה (approve)
echo  [6] יציאה
echo.
set /p choice=" בחר אפשרות (1-6): "

if "%choice%"=="1" goto run_default
if "%choice%"=="2" goto run_6h
if "%choice%"=="3" goto run_48h
if "%choice%"=="4" goto run_weekly
if "%choice%"=="5" goto approve
if "%choice%"=="6" goto end

echo  אפשרות לא חוקית.
goto end

:run_default
echo.
echo  מריץ חיפוש...
%PYTHON% "%SCRIPTS_DIR%\run_search.py"
goto done

:run_6h
echo.
echo  מריץ חיפוש — 6 שעות אחורה...
%PYTHON% "%SCRIPTS_DIR%\run_search.py" --hours 6
goto done

:run_48h
echo.
echo  מריץ חיפוש — 48 שעות אחורה...
%PYTHON% "%SCRIPTS_DIR%\run_search.py" --hours 48
goto done

:run_weekly
echo.
echo  מריץ חיפוש שבועי — 168 שעות אחורה...
%PYTHON% "%SCRIPTS_DIR%\run_search.py" --hours 168 --count 15
goto done

:approve
echo.
echo  מעביר כתבות מאושרות לטיוטה...
%PYTHON% "%SCRIPTS_DIR%\approve.py"
goto done

:done
echo.
pause

:end
endlocal
