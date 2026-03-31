# AI News Pipeline — Windows Task Scheduler Setup
# ================================================
# הרץ את הסקריפט הזה פעם אחת כדי להגדיר את המשימה היומית.
# פתח PowerShell כ-Administrator ואז הרץ:
#   .\setup_scheduler.ps1

$TaskName    = "AI-News-Pipeline-Daily"
$ScriptPath  = "C:\Claude_Code_Projects\Brain_Workshop\AI_News\pipeline\scripts\run_search.py"
$PythonExe   = "python"   # שנה ל-"C:\Python312\python.exe" אם צריך נתיב מלא
$RunTime     = "16:00"    # שעת הרצה יומית — שנה לפי הצורך

# בדוק אם המשימה כבר קיימת
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "משימה '$TaskName' כבר קיימת. מוחק ומגדיר מחדש..." -ForegroundColor Yellow
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

# הגדר את פעולת ההרצה
$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "`"$ScriptPath`"" `
    -WorkingDirectory "C:\Claude_Code_Projects\Brain_Workshop\AI_News\pipeline\scripts"

# הגדר לוח זמנים — כל יום בשעה $RunTime
$Trigger = New-ScheduledTaskTrigger `
    -Daily `
    -At $RunTime

# הגדר הגדרות (הרץ גם אם המחשב על סוללה, אל תעצור אחרי 3 שעות)
$Settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable

# רשום את המשימה
Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "AI News Pipeline — חיפוש יומי אוטומטי של כתבות AI מ-RSS Feeds" `
    -RunLevel Highest

Write-Host ""
Write-Host "✓ משימה '$TaskName' נוצרה בהצלחה!" -ForegroundColor Green
Write-Host "  רצה כל יום בשעה $RunTime"
Write-Host ""
Write-Host "פקודות שימושיות:"
Write-Host "  הרץ עכשיו:   Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "  בטל משימה:  Unregister-ScheduledTask -TaskName '$TaskName'"
Write-Host "  צפה בסטטוס: Get-ScheduledTask -TaskName '$TaskName'"
Write-Host ""
Write-Host "חשוב: ודא שמשתנה הסביבה ANTHROPIC_API_KEY מוגדר במערכת (System Environment Variables)."
