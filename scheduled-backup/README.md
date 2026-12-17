# Scheduled backup of the wrapup database (Windows)

Runs the helper's `backup` command every night and raises a notification if it fails. The backup itself (what is in the zip, how to restore) is described in `skill/README.md`, under "Backups".

## Files

- `install-backup-task.ps1`: installs or removes the Windows scheduled task. No administrator rights needed.
- `wrapup-backup.ps1`: what the task runs. The installer copies it to `%USERPROFILE%\.wrapup\`, so the task doesn't depend on this repository's location.

## Install

From PowerShell in this folder, replace the example path with your own backup folder. Reinstalling the skill preserves the Windows user setting and scheduled task. A backup restore on another machine does not recreate them. Run this installer there to choose a destination.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File install-backup-task.ps1 -BackupDir "Z:\Backups\Wrapup"
```

Options: `-Time 02:30` (daily start time), `-Keep 30` (backups kept; older ones are deleted, but `-before-restore` backups are never deleted), `-Helper <path>` (default `~/.claude/skills/wrapup/qdrant_memory.py`), `-Python <path>` (default: `python` on PATH), `-TaskName`. Running it again replaces the task with the new settings. `-Uninstall` removes the task. The backups and the environment variable are left alone.

The installer:

1. Registers the task "Wrapup Qdrant backup". It runs daily, as the current user, only while that user is logged on. Docker Desktop and the notification need the user's session. A run missed because the PC was off or asleep starts as soon as possible afterwards. Time limit: 30 minutes.
2. Turns a mapped network drive into its UNC path for the task (`Z:\Backups\Wrapup` might become `\\server\share\Backups\Wrapup`), so the task works even before the drive reconnects after a restart.
3. Sets the user environment variable `WRAPUP_BACKUP_DIR` to the backup folder, so a manual `backup` or `restore` uses it without `--dir`. Terminals and agents started before that only see it after a restart.

## When a backup fails

Three things happen:

- **A Windows notification** ("Wrapup database backup FAILED", with the error). It stays in the notification centre if you're away. If notifications can't be shown, a `msg` pop-up is used instead.
- **`%USERPROFILE%\.wrapup\backup-status.json`** records the failure. At the start of the next agent session, the wrapup brief (the SessionStart hook) prints a warning, and so does the helper's `health`. The same warning appears if the last successful backup is more than 3 days old.
- **`%USERPROFILE%\.wrapup\backup.log`** has the full output of every run.

Common causes: Docker Desktop not running and not starting in time, the network share unreachable, Python or the helper moved. Run the task again with `Start-ScheduledTask -TaskName 'Wrapup Qdrant backup'`, or run `python qdrant_memory.py backup` directly.

To see what a failure notification looks like without breaking anything:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.wrapup\wrapup-backup.ps1" -TestAlert
```

## Checking it

```powershell
Get-ScheduledTaskInfo -TaskName 'Wrapup Qdrant backup'   # LastRunTime, LastTaskResult (0 = OK), NextRunTime
Get-Content "$env:USERPROFILE\.wrapup\backup-status.json"
Get-Content "$env:USERPROFILE\.wrapup\backup.log" -Tail 30
```

## Other systems

On macOS or Linux, schedule `python qdrant_memory.py backup --dir <folder> --keep 30` with cron or launchd. The status file and the brief warning work the same way. Only the notification is Windows-specific.
