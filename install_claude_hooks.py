#!/usr/bin/env python3
"""Add or update the wrapup hooks in Claude Code's user settings (~/.claude/settings.json).

Called by install.ps1; can also be run by hand:
    python install_claude_hooks.py --helper "C:/Users/me/.claude/skills/wrapup/qdrant_memory.py" [--dry-run]

Only hook entries whose command runs qdrant_memory.py are touched. Every other setting and
hook is left as it is. The file is rewritten only when something changes, and the previous
version is kept as settings.json.wrapup-bak. Standard library only.
"""
import argparse
import json
import os
import shutil
import sys

# (event, matcher, helper arguments, timeout in seconds). Each entry is identified by its
# event and the helper's first argument, so re-running the installer updates it in place.
HOOKS = (
    ("SessionStart", "startup|resume|clear|compact", "brief --hook", 10),
    ("PreCompact", "*", "pre-compact", 2),
    ("SessionEnd", "*", "session-end", 2),
)


def helper_subcommand(command):
    """The qdrant_memory.py subcommand a hook command runs, or None if it isn't ours."""
    marker = 'qdrant_memory.py"'
    if marker not in command:
        return None
    rest = command.split(marker, 1)[1].split()
    return rest[0] if rest else ""


def merge(settings, helper):
    """Return a list of changes made to settings (in place)."""
    changes = []
    hooks = settings.setdefault("hooks", {})
    for event, matcher, args, timeout in HOOKS:
        sub = args.split()[0]
        wanted_command = f'python "{helper}" {args}'
        groups = hooks.setdefault(event, [])
        found = None
        for group in groups:
            for hook in group.get("hooks", []):
                if helper_subcommand(hook.get("command", "")) == sub:
                    found = (group, hook)
                    break
            if found:
                break
        if found is None:
            entry = {"type": "command", "command": wanted_command, "timeout": timeout}
            groups.append({"matcher": matcher, "hooks": [entry]})
            changes.append(f"added {event} {sub}")
            continue
        group, hook = found
        if group.get("matcher") != matcher:
            group["matcher"] = matcher
            changes.append(f"{event} {sub}: matcher set to {matcher}")
        if hook.get("command") != wanted_command:
            hook["command"] = wanted_command
            changes.append(f"{event} {sub}: command updated")
        if hook.get("timeout") != timeout:
            hook["timeout"] = timeout
            changes.append(f"{event} {sub}: timeout set to {timeout}")
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--helper", required=True, help="full path of the installed qdrant_memory.py")
    parser.add_argument("--settings", default=os.path.join(os.path.expanduser("~"), ".claude", "settings.json"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    helper = args.helper.replace("\\", "/")

    settings = {}
    if os.path.exists(args.settings):
        with open(args.settings, encoding="utf-8") as handle:
            text = handle.read()
        settings = json.loads(text) if text.strip() else {}
    changes = merge(settings, helper)
    if not changes:
        print("Claude hooks: already up to date")
        return 0
    for change in changes:
        print("Claude hooks: " + change + (" (dry run)" if args.dry_run else ""))
    if args.dry_run:
        return 0
    if os.path.exists(args.settings):
        shutil.copy2(args.settings, args.settings + ".wrapup-bak")
    os.makedirs(os.path.dirname(args.settings), exist_ok=True)
    tmp = args.settings + ".wrapup-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, args.settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
