<#
.SYNOPSIS
Runs the wrapup helper's backup and shows a Windows notification if it fails.

.DESCRIPTION
Started by the scheduled task that install-backup-task.ps1 creates. Writes a log to
%USERPROFILE%\.wrapup\backup.log. On failure it also records the error in
%USERPROFILE%\.wrapup\backup-status.json (if the helper couldn't), so the wrapup
session-start brief warns the next agent session too.

Works in Windows PowerShell 5.1 and PowerShell 7.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File wrapup-backup.ps1 -Python C:\...\python.exe -Helper C:\...\qdrant_memory.py -BackupDir \\server\share\backups
.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File wrapup-backup.ps1 -TestAlert
#>
param(
    [string]$Python,
    [string]$Helper,
    [string]$BackupDir,
    [int]$Keep = 30,
    [switch]$TestAlert
)

$stateDir = Join-Path $env:USERPROFILE '.wrapup'
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
$log = Join-Path $stateDir 'backup.log'
$statusFile = Join-Path $stateDir 'backup-status.json'

function Show-WrapupAlert([string]$Title, [string]$Text) {
    try {
        [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent(
            [Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $lines = $template.GetElementsByTagName('text')
        [void]$lines.Item(0).AppendChild($template.CreateTextNode($Title))
        [void]$lines.Item(1).AppendChild($template.CreateTextNode($Text))
        $toast = New-Object Windows.UI.Notifications.ToastNotification $template
        # Windows PowerShell's registered app id, so the toast is allowed and kept in the notification centre.
        $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    } catch {
        # No toast support (for example PowerShell 7 without WinRT): fall back to a message box.
        & msg.exe $env:USERNAME "$Title`r`n$Text" 2>$null
    }
}

function Get-UtcStamp {
    (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'+00:00'")
}

if ($TestAlert) {
    Show-WrapupAlert 'Wrapup backup: test alert' 'This is how a failed overnight backup will be reported.'
    exit 0
}

$started = Get-UtcStamp
$statusWritten = if (Test-Path -LiteralPath $statusFile) { (Get-Item -LiteralPath $statusFile).LastWriteTimeUtc } else { $null }
$code = 1
try {
    if (-not ($Python -and $Helper -and $BackupDir)) { throw 'Give -Python, -Helper and -BackupDir.' }
    if (-not (Test-Path -LiteralPath $Helper)) { throw "Helper not found: $Helper" }
    $output = & $Python $Helper backup --dir $BackupDir --keep $Keep 2>&1 | ForEach-Object { "$_" } | Out-String
    $code = $LASTEXITCODE
} catch {
    $output = "error: $($_.Exception.Message)"
    $code = 1
}

Add-Content -LiteralPath $log -Encoding UTF8 -Value "===== $started UTC, exit code $code`r`n$($output.Trim())"
# Keep the log short.
$all = Get-Content -LiteralPath $log -Encoding UTF8
if ($all.Count -gt 3000) { Set-Content -LiteralPath $log -Encoding UTF8 -Value ($all | Select-Object -Last 2000) }

if ($code -ne 0) {
    $message = ($output -split "`r?`n" | Where-Object { $_ -match '^error:' } | Select-Object -Last 1)
    if (-not $message) { $message = ($output -split "`r?`n" | Where-Object { $_ -match '\S' } | Select-Object -Last 1) }
    if (-not $message) { $message = "exit code $code" }
    $message = ($message -replace '^error:\s*', '').Trim()
    # The helper records its own failures; this covers failures before it ran (no Python, no helper).
    try {
        $helperWrote = (Test-Path -LiteralPath $statusFile) -and
            ((Get-Item -LiteralPath $statusFile).LastWriteTimeUtc -ne $statusWritten)
        $status = $null
        if (Test-Path -LiteralPath $statusFile) { $status = Get-Content -LiteralPath $statusFile -Raw | ConvertFrom-Json }
        if (-not $status) { $status = New-Object psobject }
        if (-not $helperWrote -or $status.ok -ne $false) {
            $status | Add-Member -Force NoteProperty ok $false
            $status | Add-Member -Force NoteProperty last_attempt $started
            $status | Add-Member -Force NoteProperty error $message
            [IO.File]::WriteAllText($statusFile, ($status | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
        }
    } catch { }
    Show-WrapupAlert 'Wrapup database backup FAILED' "$message  Log: $log"
}
exit $code
