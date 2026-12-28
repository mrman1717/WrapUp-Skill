# Wrapup — a second brain skill for AI coding agents

**Wrapup is a private, local-first second brain for Claude Code, Codex and Kimi Code.** It gives your AI assistants persistent, searchable memory across sessions, projects and agents. You decide what they remember.

**Version 1.2.0** · By [mrman1717](https://github.com/mrman1717) · [Apache License 2.0](LICENSE)

## Quick start

You need Python 3.8+, Node.js 18+ and at least one of Claude Code, Codex or Kimi Code.

```sh
npx wrapup-skill@latest install --dry-run   # preview the changes
npx wrapup-skill@latest install
```

Start a new session in your agent and run `/wrapup` (`$wrapup` in Codex) before you finish. That's enough to save handoffs and search the current project by words. To search by meaning and across projects, add [Docker and Ollama](#requirements).

## See it work

Save in Claude Code on Monday, then pick it up in Codex on Thursday. This is a shortened illustration using a made-up project:

```text
Claude Code, Monday
> /wrapup
  Saved "Move orders from SQLite to PostgreSQL"
  Decision: PostgreSQL, because two workers writing at once kept locking SQLite.
  Next step: add the rollback test.

Codex, Thursday, same project
> $wrapup recall why we changed the database
  From Monday's Claude Code handoff: two workers writing at once kept locking
  SQLite, so you moved orders to PostgreSQL. The rollback test is still to do.
```

Each handoff is a Markdown file in your project that you can read and edit.

## Features

| Capability | How it works |
|---|---|
| Persistent memory | Save decisions, completed work, test results and next steps in Markdown files you can read and edit. |
| Semantic search | Search by meaning with a local Ollama model. Word search works when the model is unavailable. |
| Cross-project recall | Search one project or use `recall all` to find relevant work across projects. |
| Shared agent memory | Save a handoff in one supported agent and recall it in another using the same local store. |
| Reference notes | Keep reusable knowledge alongside handoffs, scoped to one project or available globally. |
| Recurring preferences | Run `prefs` to identify preferences that appear repeatedly in your handoffs. |
| Approval for lasting instructions | Review the proposed wording before the agent adds a preference to an instruction file. |
| Local storage | Handoffs live in each project's `handoffs/` folder. A local Qdrant database indexes them for search. |
| Automatic context recall | Claude Code loads a short brief from the latest project handoff when a session starts or resumes. |
| Forgotten session recovery | Claude Code can reconstruct a missed handoff from an available transcript and asks before saving it. |
| Context compaction reminders | Claude Code flags unsaved sessions before compaction so the next wrap-up can include earlier turns. |
| Backup and recovery | Back up and restore the database manually. On Windows, schedule nightly backups with failure notifications. |

## Requirements

Check this list before you install. Wrapup runs with just Python and one supported agent, but you need Docker, Ollama and an embedding model to get everything out of it. The installer doesn't install any of these for you.

| Requirement | Needed? | Why |
|---|---|---|
| Claude Code, Codex or Kimi Code | Required (at least one) | Wrapup is a skill for these agents. Automatic recall at session start, forgotten-session recovery and compaction reminders use hooks, so they work in Claude Code only. |
| Python 3.8 or later | Required | Runs the helper, `qdrant_memory.py`. It uses only the standard library, so there are no pip packages to install. |
| Node.js 18 or later | For the npm installer | Runs `npx wrapup-skill`. Not needed if you use the ZIP and PowerShell installer. |
| PowerShell 7 (`pwsh`) | For the ZIP installer | Runs `install.ps1`. Not needed if you use npm. |
| Docker (Docker Desktop on Windows and macOS) | Recommended | Runs the local Qdrant database (about 80 MB to download) that lets you search across projects and agents. The helper creates and starts the container itself. Without Docker, saves still go to Markdown files, but recall only searches the current project's files. |
| Ollama | Recommended | Runs the local embedding model that powers search by meaning. Without it, recall falls back to word search, so you have to use the same words the handoff did. |
| `embeddinggemma` model | Recommended | The default search model (about 620 MB). Run `ollama pull embeddinggemma`. |
| `nomic-embed-text` model | Optional | A smaller alternative (about 270 MB, Apache 2.0 licence instead of the Gemma Terms of Use). Run `ollama pull nomic-embed-text`, then switch with `/wrapup config nomic-embed-text` (`$wrapup` in Codex). |
| Windows | Optional | Only needed for the nightly scheduled backup with failure notifications. Manual backup and restore work on any system. |

Allow about 1 GB of disk space for the full setup (the Qdrant image and the `embeddinggemma` model). After installing, run `npx wrapup-skill@latest doctor` to check Python, Docker and Ollama, then run `/wrapup setup` (`$wrapup setup` in Codex) once to start Qdrant.

Fresh installations use collection `session_wrapups`, container `wrapup-qdrant` and volume `wrapup-qdrant-data`. Existing installations keep their original names and data. On an upgrade, let the helper detect your existing store instead of running the fresh-install command below.

```bash
docker run -d --name wrapup-qdrant --restart unless-stopped \
  -p 127.0.0.1:6333:6333 -v wrapup-qdrant-data:/qdrant/storage qdrant/qdrant:v1.20.0
```

## Install

### npm CLI

Use Node.js 18+ and Python 3.8+ on your PATH. The CLI has no third-party dependencies or automatic install scripts. Preview changes before installing.

```sh
npx wrapup-skill@latest install --dry-run
npx wrapup-skill@latest install
```

[View wrapup-skill on npm](https://www.npmjs.com/package/wrapup-skill). For a specific release, replace `@latest` with its version, for example `@1.1.0`. You can also download the npm tarball or the PowerShell installer from [GitHub Releases](https://github.com/mrman1717/WrapUp-Skill/releases/latest).

By default the installer looks for existing Claude Code, Codex and Kimi Code profiles. Select agents explicitly with `--claude`, `--codex`, `--kimi` or `--all`. For example, `npx wrapup-skill@latest install --codex` installs only the Codex skill. Claude hooks are enabled unless you pass `--no-hooks`. The installer writes under your home folder and backs up changed Claude settings. It does not install Python, start Docker or download models.

| Command | Purpose |
|---|---|
| `npx wrapup-skill@latest status` | Show installed versions and check local Qdrant connectivity. |
| `npx wrapup-skill@latest doctor` | Also check Python, Docker and Ollama availability. |
| `npx wrapup-skill@latest update` | Refresh existing installations using this CLI version. |
| `npx wrapup-skill@latest uninstall --dry-run` | Preview which installations would be removed. |
| `npx wrapup-skill@latest uninstall --yes` | Remove managed skill files and matching Claude hooks. Handoffs, notes, backups and database storage stay in place. |

Back up edits to installed skill files before updating or uninstalling. If you configured the optional Windows scheduled backup, disable it separately before removing the helper it uses. Use the invocation table below after installation.

### Upgrading a copy without `agent.txt`

Run `npx wrapup-skill@latest update --dry-run` to preview the upgrade. If your copy is labelled `legacy`, run the same command without `--dry-run`. Both `update` and `install` refresh the prompt and helper and add the correct marker automatically. Later updates use that marker. Uninstall only removes marked copies.

The CLI recognises older copies by a `wrapup` prompt that references `qdrant_memory.py` and a helper containing Wrapup's collection name and save and recall commands. If `status` reports `unrecognised`, check both files and any existing marker. A blank or mismatched marker blocks migration. Back up the folder and review its contents before moving it aside for a fresh install.

### ZIP and PowerShell

Download the **Wrapup-X.Y.Z.zip** asset from the [latest release](https://github.com/mrman1717/WrapUp-Skill/releases/latest). Extract it and run the installer from that folder. It writes to your user profile. Review the scripts first. Use `-DryRun` to preview the changes.

```powershell
pwsh -File install.ps1
```

| Agent | Installed at | Invocation |
|---|---|---|
| Claude Code | `~/.claude/skills/wrapup/` | `/wrapup`, `/wrapup recent`, `/wrapup recall <query>` |
| Codex | `~/.agents/skills/wrapup/` | `$wrapup`, `$wrapup recent`, `$wrapup recall <query>` |
| Kimi Code | `~/.kimi-code/skills/wrapup/` | `/wrapup` (or `/wrap up`), `/wrapup recent`, `/wrapup recall <query>` |

Re-run it after changing anything in `skill/`. See [skill/README.md](skill/README.md) for what it writes, every command, backups and moving to another machine.

## Files

The distribution ZIP contains the installer, the skill, the backup scripts and their guides. Tests and contributor guides are available only in the source repository.

- `skill/`: the skill. `SKILL.md` (one prompt for every agent), `qdrant_memory.py` (the helper, Python 3, no packages) and the offline tests. Full documentation in [skill/README.md](skill/README.md).
- `install.ps1`: installs the skill for Claude Code, Codex and Kimi Code, and the Claude Code hooks.
- `install_claude_hooks.py`: adds or updates the wrapup hooks in `~/.claude/settings.json` (called by `install.ps1`).
- `scheduled-backup/`: a Windows scheduled task that backs up the handoff database nightly.
- `AGENTS.md`: instructions for agents working on this repository or porting the skill.
- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Release guide](RELEASING.md)

## Port it to another agent

Give the agent this repository and ask it to follow `AGENTS.md`. Add the new agent to `install.ps1` and, where needed, a runtime-notes block in `skill/SKILL.md`, rather than forking the prompt.

## Privacy

Handoffs can contain private project details. Never save passwords, API keys, tokens, credentials, private keys, `.env` contents or other secrets. Don't commit real handoff exports, backups or Qdrant data to this repository.

## To-do

These ideas are for future releases.

- [ ] **Automatic knowledge linking** — Connect related decisions, projects and discoveries.
- [ ] **Contradiction detection** — Flag conflicting information and show which account is newer.
- [ ] **Memory consolidation** — Turn repeated handoff details into reusable notes.
- [ ] **Proactive recall** — Suggest relevant memories during a conversation without waiting for a search.
- [ ] **Memory freshness** — Flag information that may be out of date for review.
- [ ] **Decision history** — Trace how a decision changed over time and why.
- [ ] **Visual dashboard** — Browse, search and manage memories outside an AI agent.
- [ ] **Automatic capture** — Let users opt in to saving handoffs without invoking Wrapup each time.

## Preparing a distribution from source

Wrapup uses [semantic versioning](https://semver.org/). Choose the highest applicable change since the last release. Run the matching command once per release in the source checkout.

| Change | Command |
|---|---|
| Documentation or backwards-compatible fixes | `python release.py --bump patch` |
| Backwards-compatible features | `python release.py --bump minor` |
| Breaking changes to commands, configuration or stored data | `python release.py --bump major` |

The command updates the skill metadata and the version above. Reinstall with `pwsh -File install.ps1` to refresh the agent copies. Run the tests and build the distribution.

    python -m unittest test_release
    python -m unittest discover -s skill
    python release.py
    python release.py --build

The build checks both versions and creates `Wrapup-X.Y.Z.zip`. Use `python release.py --version` for the version number. Prefix it with `v` for the Git tag and GitHub Release. Attach the checked ZIP to that release and leave previous tags unchanged.

Share only the checked ZIP. A repository clone or an automatically generated source archive bypasses this check. Review the contents before publishing. Automated checks can miss sensitive information in ordinary prose.

The check runs locally and reports file names, line numbers and issue types without quoting matching text. It checks for common credentials, personal paths, network shares, machine settings and local identifiers. To block extra names or server addresses, put one literal value per line in ~/.wrapup/private-terms.txt outside the repository. The checker never includes that file in the ZIP.
