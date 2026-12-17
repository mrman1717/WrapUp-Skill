<#
.SYNOPSIS
Installs the wrapup skill from skill/ for Claude Code, Codex and Kimi Code.

.DESCRIPTION
For each agent it copies skill/qdrant_memory.py into the agent's skills folder, writes
agent.txt (so the helper knows which agent it is), and writes a SKILL.md made from
skill/SKILL.md: the agent's own header fields are added, {{HELPER}}, {{AGENT}}, {{INVOKE}}
and {{SESSION}} are filled in, and only that agent's <!-- if:... --> blocks are kept.
For Claude Code it also adds or updates the wrapup hooks in ~/.claude/settings.json
(via install_claude_hooks.py; nothing else in that file changes).

Re-run it after any change in skill/. It is safe to repeat.

.EXAMPLE
pwsh -File install.ps1
pwsh -File install.ps1 -Agents claude-code -DryRun
#>
param(
    [ValidateSet('claude-code', 'codex', 'kimi-code')]
    [string[]]$Agents = @('claude-code', 'codex', 'kimi-code'),
    [switch]$NoHooks,
    [switch]$DryRun,
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'skill'
$utf8 = New-Object System.Text.UTF8Encoding($false)

$argumentHint = '[new | from-transcript | recent [n] | recall [all] <query> | show <id> | edit [id] <change> | delete <id> | sync | export [file] | import <file> [OLD=NEW] | backup [folder] | restore [file] [data|structure|both] [replace] [setup] | setup | health]'

$targets = @{
    'claude-code' = @{
        Dir     = Join-Path $HOME '.claude/skills/wrapup'
        Invoke  = '/wrapup'
        Session = '${CLAUDE_SESSION_ID}'
        Header  = { param($helper) @(
                "argument-hint: `"$argumentHint`""
                "allowed-tools: Bash(python `"$helper`" *) Read"
            ) }
    }
    'codex'       = @{
        Dir     = Join-Path $HOME '.agents/skills/wrapup'
        Invoke  = '$wrapup'
        Session = ''
        Header  = { param($helper) @() }
    }
    'kimi-code'   = @{
        Dir     = Join-Path $HOME '.kimi-code/skills/wrapup'
        Invoke  = '/wrapup'
        Session = ''
        Header  = { param($helper) @(
                'type: prompt'
                'whenToUse: When the user invokes /wrapup or /wrap up, asks to save or wrap up the current session for later, or asks to recall, show, edit or delete earlier session handoffs'
                'disableModelInvocation: false'
            ) }
    }
}

function Build-Skill([string]$agent, [hashtable]$target, [string]$helper) {
    $lines = (Get-Content -Raw -Encoding utf8 (Join-Path $source 'SKILL.md')) -replace "`r`n", "`n" -split "`n"
    if ($lines[0] -ne '---') { throw 'skill/SKILL.md must start with front matter' }
    $end = [Array]::IndexOf($lines, '---', 1)
    $header = @($lines[1..($end - 1)]) + @(& $target.Header $helper)
    $body = New-Object System.Collections.Generic.List[string]
    $keep = $true
    foreach ($line in $lines[($end + 1)..($lines.Count - 1)]) {
        if ($line -eq '<!-- source-note -->') { $keep = $false; continue }
        if ($line -eq '<!-- end-source-note -->') { $keep = $true; continue }
        if ($line -match '^<!-- if:([a-z-]+) -->$') { $keep = ($Matches[1] -eq $agent); continue }
        if ($line -eq '<!-- endif -->') { $keep = $true; continue }
        if ($keep) { $body.Add($line) }
    }
    $text = (@('---') + $header + @('---') + $body) -join "`n"
    $text = $text -replace "`n{3,}", "`n`n"
    $text = $text.Replace('{{HELPER}}', $helper).Replace('{{AGENT}}', $agent).
        Replace('{{INVOKE}}', $target.Invoke).Replace('{{SESSION}}', $target.Session)
    if ($text -match '\{\{[A-Z]+\}\}') { throw "Unfilled placeholder $($Matches[0]) in SKILL.md for $agent" }
    return $text.TrimEnd() + "`n"
}

foreach ($agent in $Agents) {
    $target = $targets[$agent]
    $dir = $target.Dir
    $helper = (Join-Path $dir 'qdrant_memory.py') -replace '\\', '/'
    $skill = Build-Skill $agent $target $helper
    $existing = if (Test-Path (Join-Path $dir 'SKILL.md')) { Get-Content -Raw -Encoding utf8 (Join-Path $dir 'SKILL.md') } else { $null }
    $state = if ($null -eq $existing) { 'new' } elseif (($existing -replace "`r`n", "`n") -eq $skill) { 'unchanged' } else { 'updated' }
    Write-Host "$agent -> $dir (SKILL.md $state)"
    if ($DryRun) { continue }
    New-Item -ItemType Directory -Force $dir | Out-Null
    [IO.File]::WriteAllText((Join-Path $dir 'SKILL.md'), $skill, $utf8)
    Copy-Item (Join-Path $source 'qdrant_memory.py') (Join-Path $dir 'qdrant_memory.py') -Force
    [IO.File]::WriteAllText((Join-Path $dir 'agent.txt'), "$agent`n", $utf8)
}

if ($Agents -contains 'claude-code' -and -not $NoHooks) {
    $helper = (Join-Path $targets['claude-code'].Dir 'qdrant_memory.py') -replace '\\', '/'
    $hookArgs = @((Join-Path $PSScriptRoot 'install_claude_hooks.py'), '--helper', $helper)
    if ($DryRun) { $hookArgs += '--dry-run' }
    & $Python @hookArgs
    if ($LASTEXITCODE -ne 0) { throw "install_claude_hooks.py failed with exit code $LASTEXITCODE" }
}
if ($DryRun) { Write-Host 'Dry run: nothing was written.' }
