<#
.SYNOPSIS
Installs (or removes) the nightly wrapup database backup as a Windows scheduled task.

.DESCRIPTION
- Copies wrapup-backup.ps1 to %USERPROFILE%\.wrapup\ so the task doesn't depend on this repository.
- Registers a daily task (default 02:30) that runs it as the current user, only while that
  user is logged on (Docker Desktop and the notification need the user's session). A run
  missed because the PC was off or asleep starts as soon as possible afterwards.
- Converts a mapped network drive (for example Z:\) to its \\server\share path for the
  task, so it works even before the drive reconnects.
- Sets the user environment variable WRAPUP_BACKUP_DIR to the backup folder, so manual
  'backup' and 'restore' commands use it by default.

No administrator rights are needed. Run from PowerShell:

  powershell -NoProfile -ExecutionPolicy Bypass -File install-backup-task.ps1 -BackupDir "Z:\Backups\Wrapup"

Remove it again with -Uninstall (the backups and the environment variable are left alone).
#>
param(
    [string]$BackupDir,
    [string]$Helper = (Join-Path $env:USERPROFILE '.claude\skills\wrapup\qdrant_memory.py'),
    [string]$Python,
    [string]$Time = '02:30',
    [int]$Keep = 30,
    [string]$TaskName = 'Wrapup Qdrant backup',
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'

if ($Uninstall) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    "Removed scheduled task '$TaskName'. Backups and WRAPUP_BACKUP_DIR were left alone."
    return
}
if (-not $BackupDir) { throw 'Give -BackupDir, the folder the backups go to.' }
if (-not (Test-Path -LiteralPath $Helper)) { throw "Helper not found: $Helper (give -Helper)." }
if (-not $Python) {
    # The command on PATH (for a Microsoft Store Python, its stable alias rather than a versioned folder).
    $Python = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
}
if (-not (Test-Path -LiteralPath $Python)) { throw "Python not found: $Python (give -Python)." }

# A mapped drive letter may not be connected when the task starts; use the UNC path instead.
$taskDir = $BackupDir
if ($BackupDir -match '^([A-Za-z]):\\?(.*)$') {
    $drive = Get-PSDrive -Name $Matches[1] -PSProvider FileSystem -ErrorAction SilentlyContinue
    if ($drive -and $drive.DisplayRoot -and $drive.DisplayRoot.StartsWith('\\')) {
        $taskDir = Join-Path $drive.DisplayRoot $Matches[2]
    }
}
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$stateDir = Join-Path $env:USERPROFILE '.wrapup'
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
$runner = Join-Path $stateDir 'wrapup-backup.ps1'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'wrapup-backup.ps1') -Destination $runner -Force

$arguments = @(
    '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden',
    '-File', "`"$runner`"", '-Python', "`"$Python`"", '-Helper', "`"$Helper`"",
    '-BackupDir', "`"$taskDir`"", '-Keep', $Keep
) -join ' '
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $stateDir
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description 'Backs up the wrapup skill''s Qdrant handoff database to a zip (see scheduled-backup\README.md in the Wrapup repository).' `
    -Force | Out-Null

[Environment]::SetEnvironmentVariable('WRAPUP_BACKUP_DIR', $BackupDir, 'User')

"Installed scheduled task '$TaskName': daily at $Time, keeping the newest $Keep backups."
"  Backup folder (task): $taskDir"
"  Python:               $Python"
"  Helper:               $Helper"
"  Runner:               $runner"
"  Log:                  $(Join-Path $stateDir 'backup.log')"
"Set user variable WRAPUP_BACKUP_DIR=$BackupDir (new terminals pick it up)."
"Run it now with: Start-ScheduledTask -TaskName '$TaskName'"
