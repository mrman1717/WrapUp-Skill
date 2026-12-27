# Wrapup skill (Claude Code, Codex and Kimi Code)

One skill for every agent. It saves the current session as a structured handoff and recalls saved handoffs later, so work survives new sessions and context compaction and can pass between agents (Claude Code, Kimi Code, Codex, Gemini CLI and others).

## How it stores handoffs

Each handoff is kept in two places:

1. **A Markdown file** in `<project>/handoffs/`, named `YYYY-MM-DD-HHMM-<title>-<id8>.md`. This is the source of truth. Any agent or person can read it, and it can be edited by hand. The first save also writes `handoffs/README.md`, which explains the folder to other agents.
2. **A Qdrant point** in the collection `session_wrapups` at `http://127.0.0.1:6333`, the same collection the Kimi and Codex versions use. It is the cross-project index and a backup of the files.

If Qdrant is down, saving still writes the file, and project-scoped `recent` and `recall` still work from the files. `sync` indexes the files once Qdrant is back.

## Files

- `SKILL.md`: the skill prompt, written once for every agent. It contains placeholders (`{{HELPER}}`, `{{AGENT}}`, `{{INVOKE}}`, `{{SESSION}}`) and per-agent `<!-- if:... -->` blocks that the installer fills in.
- `qdrant_memory.py`: the helper. Python 3.8+, standard library only (search by meaning uses a local Ollama model, see "Search modes"). Every command and flag the original Kimi helper had still works.
- `test_qdrant_memory.py`: offline unit tests in the source repository.
- `../install.ps1`: installs the skill for each agent (see "Install").
- `../install_claude_hooks.py`: adds or updates the wrapup hooks in `~/.claude/settings.json`, called by `install.ps1`.
- `../scheduled-backup/`: a Windows scheduled task that runs `backup` nightly (see "Backups").

## Install

With Node.js 18+ and Python 3.8+, run `npx --package=https://github.com/mrman1717/WrapUp-Skill/releases/latest/download/wrapup-skill.tgz wrapup-skill install --dry-run` to preview detected agents, then repeat without `--dry-run`. See the [CLI guide](../README.md#npm-cli) for selection, updates, diagnostics and removal. Only the CLI and skill files are needed for npm installation. For the optional scheduled backup scripts, download the release ZIP.

From the repository root, in PowerShell:

```powershell
pwsh -File install.ps1              # all three agents
pwsh -File install.ps1 -DryRun      # show what would change
pwsh -File install.ps1 -Agents claude-code,codex   # only some
```

For each agent it writes three files into the agent's skills folder:

| Agent | Folder | Invocation |
|---|---|---|
| Claude Code | `~/.claude/skills/wrapup/` | `/wrapup`, `/wrapup recent`, `/wrapup recall <query>` |
| Codex | `~/.agents/skills/wrapup/` | `$wrapup`, `$wrapup recent`, `$wrapup recall <query>` |
| Kimi Code | `~/.kimi-code/skills/wrapup/` | `/wrapup` or `/wrap up`, with the same arguments |

- `qdrant_memory.py`, copied unchanged.
- `agent.txt`, holding the agent's name (`claude-code`, `codex` or `kimi-code`). The helper reads it to record who saved or updated a handoff, so no agent needs to set `WRAPUP_AGENT`.
- `SKILL.md`, made from `skill/SKILL.md`: the agent's own header fields are added (Claude's `argument-hint` and `allowed-tools`; Kimi's `type`, `whenToUse` and `disableModelInvocation`), the placeholders are filled in (the helper's full path, the agent name, `/wrapup` or `$wrapup`, and for Claude `${CLAUDE_SESSION_ID}`), and only that agent's runtime notes are kept. So the installed copies differ slightly from the repository copy, on purpose.

For Claude Code it also adds or updates the wrapup hooks in `~/.claude/settings.json` (see "Start-up brief hook"). Only entries that run `qdrant_memory.py` are touched, the file is rewritten only when something changes, and the previous version is kept as `settings.json.wrapup-bak`. `-NoHooks` skips this.

The installer is safe to repeat. Re-run it after any change in `skill/`. Without PowerShell, do the same by hand: copy the helper, write `agent.txt`, and copy `SKILL.md`, replacing the placeholders and deleting the other agents' blocks.

**Agent notes:**

- **Claude Code** substitutes `$ARGUMENTS` and `${CLAUDE_SESSION_ID}` in the skill, and picks up changes without a restart.
- **Codex** has no argument substitution: the skill reads the arguments from the message after `$wrapup`. It doesn't register a `/wrapup` command or a session-start hook. Codex's sandbox may need approval for Docker, localhost requests and writes outside the workspace; a permission error doesn't mean Docker is down. On a machine where Python is managed by uv, `uv python find` gives an interpreter. Skill format: https://learn.chatgpt.com/docs/build-skills
- **Kimi Code** substitutes `$ARGUMENTS`. It has no hooks. Kimi was not run while building this layout, so after installing, try `/wrapup recent` in Kimi once.

### Qdrant (automatic)

The only prerequisite is Docker (Docker Desktop on Windows and macOS). There is nothing to set up by hand:

- **Whenever a command needs Qdrant and it isn't answering**, the helper starts the container `wrapup-qdrant`, or creates it if it doesn't exist, waits until Qdrant answers, then carries on. It also creates the collection `session_wrapups` and its payload indexes (keyword: `project_key`, `project`, `agent`, `tags`; datetime: `created_at`, `updated_at`).
- **`setup`** does all of that and also launches Docker Desktop if Docker isn't running (Windows and macOS; waits up to 3 minutes). Run it once on a new machine, or any time. It is safe to repeat. The skill runs it by itself when it sees "Docker isn't running".

```bash
python ~/.claude/skills/wrapup/qdrant_memory.py setup
```

**Upgrades** keep existing data in place. If `session_wrapups` is absent, the helper checks for `kimi_session_wrapups` before creating anything in Qdrant. Semantic collections follow the selected collection name. Docker detection checks installed containers first (including stopped ones), then surviving volumes. It recognises `kimi-wrapup-qdrant` and `kimi-wrapup-qdrant-data`. When both generations exist at the same level, the new name wins. Nothing is renamed, copied or deleted.

Use `setup` to check the selected names before troubleshooting. Set `WRAPUP_COLLECTION` to select a specific collection. Setting either `WRAPUP_CONTAINER` or `WRAPUP_VOLUME` disables Docker name detection. Set both for a custom pair. For an existing installation use the detected names in manual commands, including collection snapshots.

For a fresh installation the equivalent command is

```bash
docker run -d --name wrapup-qdrant --restart unless-stopped \
  -p 127.0.0.1:6333:6333 -v wrapup-qdrant-data:/qdrant/storage qdrant/qdrant:v1.20.0
```

New containers use a pinned image version. An existing container is never changed, whatever `qdrant/qdrant` tag it uses. To use another version for new containers, set `WRAPUP_QDRANT_IMAGE` (for example `qdrant/qdrant:v1.21.0`). Each backup records the version that was running.

The data lives in the Docker volume `wrapup-qdrant-data`, so it survives removing and recreating the container. With `--restart unless-stopped`, Qdrant comes back whenever Docker starts. The commands never launch Docker Desktop themselves (only `setup` does), so a quick `recall` doesn't stall for minutes. The `brief` hook never touches Docker or the network.

Auto-start only applies when the Qdrant URL is local (`127.0.0.1` or `localhost`). Turn it off with `WRAPUP_AUTOSTART=0`. If the port is taken by something else, the error says so.

### What it will and won't do to Docker

The helper only ever runs these Docker commands. The first four are read-only:

| Command | When |
|---|---|
| `docker info` | to check that Docker is running |
| `docker container inspect <name>` | to read the container's state, image and restart policy |
| `docker ps -a --filter volume=<volume>` | to see whether any container uses the data volume |
| `docker volume inspect <volume>` | to report whether the data volume already existed |
| `docker start <name>` | only if a container with exactly that name exists, is stopped, **and** runs a `qdrant/qdrant` image |
| `docker run ...` (as above) | only if Docker reports **"No such container"** for that name **and** no container uses the data volume |

Plus launching Docker Desktop, in `setup` only.

It never stops, removes, recreates, renames or updates a container, never changes a restart policy (`setup` only reports one), and never removes volumes or images. In Qdrant it never deletes or recreates a collection: it only creates the collection if it's missing and adds missing payload indexes. Handoff points are deleted only by `delete` and `sync --prune`.

It refuses, changing nothing, when:

- a container with the configured name exists but runs a different image
- the container is missing but its data volume is used by another container (two Qdrants on one volume would corrupt it)
- `docker container inspect` fails for any reason other than "No such container"

If the container was removed but its volume `wrapup-qdrant-data` is still there, the new container reuses that volume, so the handoffs come back. The output says whether it reused the volume or created a new one.

A side effect outside the helper's control: launching Docker Desktop also starts any other containers set to restart with Docker.

## Commands

In Claude Code and Kimi Code (in Codex, `$wrapup` instead of `/wrapup`):

| Command | What it does |
|---|---|
| `/wrapup` | Saves this session. A second `/wrapup` in the same session updates the same handoff. |
| `/wrapup new` | Saves a separate new handoff. |
| `/wrapup from-transcript` | Claude Code only. Drafts a handoff for the latest recoverable unsaved session in this project and asks before saving. |
| `/wrapup <guidance>` | Saves, with emphasis on what you describe. |
| `/wrapup recent [n]` | Newest handoffs for this project (default 5, max 20). |
| `/wrapup recall <query>` | Searches this project, then all projects if nothing matches. |
| `/wrapup recall all <query>` | Searches every project. |
| `/wrapup show <id>` | One handoff in full. |
| `/wrapup edit [id] <change>` | Changes a handoff (the latest if no id). |
| `/wrapup delete <id>` | Deletes a handoff (file and Qdrant), after asking you. |
| `/wrapup sync` | Indexes this project's files in Qdrant and restores missing files. |
| `/wrapup export [file]` | Writes every project's handoffs to one JSON file (default: your home folder). |
| `/wrapup import <file> [OLD=NEW]` | Adds handoffs from an export file, mapping moved project folders. Does a dry run first. |
| `/wrapup backup [folder]` | Backs up every handoff, the database structure and restore steps to one zip. |
| `/wrapup restore [file] [data\|structure\|both] [replace] [setup]` | Restores from a backup. Does a dry run first; `replace` asks before deleting anything. |
| `/wrapup setup` | Starts Docker Desktop if needed, then creates or starts the Qdrant container, collection and indexes. |
| `/wrapup health` | Checks Qdrant and counts handoffs. |
| `/wrapup config keep-alive <time>` | Sets how long Ollama keeps the search model in memory after each use (default 30 minutes). |
| `/wrapup unload` | Removes the search model from memory now. It stays installed. |
| `/wrapup prefs [all]` | Proposes recurring preferences for `CLAUDE.md` or a project's `AGENTS.md`; writes only what you approve. |

Ids can be shortened to their first 8 characters. Saying "wrap up" or "save this session" also triggers the skill.

The helper works the same from any shell, so any agent can use it:

```bash
H=~/.claude/skills/wrapup/qdrant_memory.py
python "$H" save --input handoff.json              # new handoff from a JSON object (or JSON on stdin)
python "$H" update --id 1a2b3c4d --input changes.json  # replace fields; {"append": {...}} adds list items
python "$H" get --id 1a2b3c4d
python "$H" delete --id 1a2b3c4d                   # removes the file and the Qdrant point
python "$H" recent --here --limit 5                # this folder; --workdir PATH, --project NAME or --all
python "$H" recall --here --query "oauth refresh"  # by meaning; --search words|MODEL; --all for every project
python "$H" config --search nomic-embed-text      # default search mode (config alone shows it)
python "$H" config --keep-alive 2h                 # how long the model stays in memory (default 30m)
python "$H" unload                                 # remove the model from memory now
python "$H" reindex --semantic                     # build missing search-by-meaning vectors
python "$H" sync                                   # files -> Qdrant; Qdrant-only handoffs -> files
python "$H" sync --prune                           # also drop index entries whose files were deleted
python "$H" sync --adopt                           # also index files whose ids belong to another folder (a moved project)
python "$H" brief                                  # short plain-text summary of the latest handoff
python "$H" reindex                                # recompute all Qdrant vectors
python "$H" export --out ~/wrapups.json            # all projects; --workdir PATH for one
python "$H" import --in ~/wrapups.json --map "C:/Projects=D:/Projects" --write-files --dry-run
python "$H" backup --dir "Z:/Backups/Wrapup" --keep 30    # one zip; default folder WRAPUP_BACKUP_DIR or ~/wrapup-backups
python "$H" restore --dry-run                      # pick a backup from the folder and preview
python "$H" restore --from FILE.zip --what both --setup [--replace --yes] [--map OLD=NEW] [--no-files]
python "$H" prefs --new --min-count 2              # recurring preferences not yet promoted or dismissed
python "$H" prefs-mark --input marks.json          # record promoted/dismissed preferences
python "$H" setup                                  # Docker Desktop + container + collection + indexes
python "$H" health
```

With no scope flag, `recent` and `recall` cover all projects, as the original helper did.

Agents should write the JSON to a temporary file and pass `--input`, rather than putting it in a heredoc. A long heredoc containing apostrophes once failed to parse in Claude Code's Bash tool, and nothing was saved. Short heredocs worked, and the exact cause wasn't reproduced. A file avoids shell quoting entirely. Stdin still works for scripts.

### JSON fields

`workdir`, `title`, `summary`, `completed`, `decisions`, `files`, `tests`, `pending`, `next_steps`, `blockers`, `preferences`, `tags`, `session`, as in the original, plus `agent` (who saved it, for example `claude-code`), `updated_by` (who last ran `update` on it) and `notes` (free Markdown, kept verbatim in a final `## Notes` section; anything after that heading, including other headings, is read back as notes). `title`, `project`, `session`, `agent` and `updated_by` are single lines: line breaks in them become spaces. `project` defaults to the folder name, and `workdir` defaults to the current folder. The helper adds `id`, `created_at`, `updated_at`, `project_key` (the normalised folder path), `md_file`, `schema_version` (2) and `embed_version` (2).

**Which agent:** when the JSON doesn't give `agent` on a save, the helper fills it in, and every `update` sets `updated_by` the same way (an `updated_by` in the update JSON takes priority). It uses the `WRAPUP_AGENT` environment variable if set, then the `agent.txt` file next to the helper (written by `install.ps1`), otherwise the install folder: a helper under `.kimi-code/` records `kimi-code`, and one under `.claude/` records `claude-code`. Otherwise it is left empty. `agent` is never changed by an update unless the update JSON sets it. The start-up brief shows both ("saved by kimi-code, updated by claude-code"). Handoffs saved before 2 Nov 2026 have no `updated_by`, and Kimi saves before then have an empty `agent`.

## Differences from the original

- **Markdown files in the project**, as described above.
- **Edit and delete:** `update`, `get` and `delete`, with id prefixes.
- **Projects are identified by full folder path,** not folder name, so two folders called `website` no longer mix. `--project NAME` still matches by name. Records saved by the original helper are matched by their stored `workdir`.
- **Search by meaning** (see "Search modes"), with the original word search as a mode and a fallback. Still no Python packages: the meaning vectors come from a local Ollama model.
- **`recent` reads every record** (paged), so it never misses the newest one.
- **Export and import** between machines (see "Moving handoffs to another machine").
- **Secret check:** `save`, `update` and `import` refuse text that looks like a private key, an API key or token (OpenAI/Anthropic `sk-`, GitHub, AWS, Slack, Google, Stripe) or `password=...` / `token=...`-style assignments. For assignments, the value must look secret-like (a digit, or at least 16 characters), so prose such as "password: required for login" or "password=/token=" passes. Variable references (`$X`, `os.environ[...]`) and placeholders (`<x>`) always pass. Nothing is written when that happens.
- **UTF-8 input on Windows:** stdin is read as UTF-8. The original used the Windows code page, which garbled non-ASCII text.
- **Qdrant sets itself up:** the container, collection and indexes are created or started on demand (see "Qdrant (automatic)"). The original only printed `docker start ...`, which failed if the container didn't exist.
- **Settings can be overridden** with environment variables. The table shows fresh installation defaults.

  | Variable | Default |
  |---|---|
  | `WRAPUP_QDRANT_URL` | `http://127.0.0.1:6333` |
  | `WRAPUP_COLLECTION` | `session_wrapups` |
  | `WRAPUP_CONTAINER` | `wrapup-qdrant` |
  | `WRAPUP_VOLUME` | `<container>-data` |
  | `WRAPUP_QDRANT_IMAGE` | `qdrant/qdrant` |
  | `WRAPUP_AUTOSTART` | `1` (set `0` to never touch Docker) |
  | `WRAPUP_SEARCH` | the search mode (see "Search modes") |
  | `WRAPUP_OLLAMA_URL` | `http://127.0.0.1:11434` |
  | `WRAPUP_KEEP_ALIVE` | `30m` (see "Memory use") |
  | `WRAPUP_AGENT` | `agent.txt` next to the helper, else guessed from the install folder (see "Which agent") |

## Reference notes

Besides handoffs (what happened in one session), the helper keeps **notes**: general knowledge worth reusing, such as how a service works, a gotcha or a supplier's details.

- **Files:** each note is a Markdown file with front matter (`kind: note`, `id`, `scope`, `project`, `workdir`, dates, `agent`, `updated_by`, `tags`), a `# Title` line and free Markdown. Project notes go in `<project>/notes/`, named `<title>-<id8>.md`. Global notes go in one folder: `WRAPUP_NOTES_DIR`, else `notes_dir` in `~/.wrapup/config.json` (set with `config --notes-dir`), else `~/wrapup-notes`. A `README.md` explaining the folder is written when the helper creates it, and always in the global folder.
- **Files without `kind: note` are ignored**, so a project's existing `notes/` folder is safe. To write a note by hand, copy one, delete its `id:` line, and run `sync`.
- **Index:** notes are in the same collection with `kind: "note"`; points without a kind are handoffs. `recent`, `brief`, handoff sync and handoff import see handoffs only, so other agents' behaviour doesn't change.
- **Commands:** `note` (JSON with `title`, `body`, `tags`, `scope` `project`|`global`, `workdir`), `note-update --id` (`title`, `body`, `tags` or `append_body`), `notes` (this project's and global notes; `--all` for every project). `get` and `delete` take note ids too. `recall` searches handoffs and notes together and labels each result with `kind` (`--kind handoff|note` for one kind). The secret check applies to notes.
- **Sync:** `sync` also indexes the project's and the global notes, gives hand-written notes an id, and writes back note files that exist only in Qdrant (`--prune` removes those entries instead).
- **Export, backup and restore** include notes (`notes` in `handoffs.json`, a `notes` count in the manifest). Restore writes note files back into their folders. Backups made before notes existed leave notes alone, even with `--replace`.
- **Trade-off:** two kinds of record share one collection. A separate collection would be cleaner but would double the search code.

## Lasting preferences

Every handoff has a `preferences` list. The same preference is often written again, in slightly different words, session after session, instead of being added to an instructions file once.

- **`prefs`** reads the preferences of every handoff (`--here`, `--workdir`, `--project` narrow it), groups them and counts the handoffs that mention each group. Exact repeats (ignoring case and punctuation) are one wording. Different wordings group when they share at least half of their distinct words (Jaccard 0.5, stop words dropped, simple stemming); rules of fewer than three words only group when they match exactly. Each result has the newest wording, up to three others, `count`, `projects`, `first_seen`, `last_seen`, up to five handoff ids and `status`. Options: `--new` hides groups already promoted or dismissed, `--min-count N`, `--limit N` (default 40).
- Check suggested matches before approving them. Similar preferences can appear in separate groups.
- **`prefs-mark`** records what happened to a preference, from `{"items": [{"text", "status", "target", "rule"}]}`: `status` is `promoted` (needs `target`, the file it went in) or `dismissed`. One item covers its whole group, because a mark matches by exact wording or by the same similarity rule. Marking the same text again replaces the old mark. The secret check applies.
- **Marks** are kept in `~/.wrapup/promoted.json`, not in Qdrant, because they aren't tied to one project. A full export (no scope flag) and every backup include them as `prefs_marks`; import and restore merge them in, even with `--replace`, and never remove a mark.
- **The helper never edits instruction files.** The skill's `prefs` command has the agent pick the lasting preferences, choose the file (general ones in `~/.claude/CLAUDE.md`, project ones in that project's `AGENTS.md`), show the exact change, and write only what the user approves, then run `prefs-mark`.

## Search modes

`recall` has three modes:

| Mode | What it is | Licence |
|---|---|---|
| `embeddinggemma` (default) | Google's EmbeddingGemma (300M parameters), run locally by Ollama | Gemma Terms of Use |
| `nomic-embed-text` | Nomic Embed Text v1.5 (137M), run locally by Ollama | Apache 2.0 |
| `words` | The original word search: query words found by word, stem or prefix, plus a hashed-vector similarity and a bonus for title and tag matches | (part of the helper) |

The two model modes score each handoff as 80% meaning (cosine similarity between the query's and the handoff's vectors) and 20% the word score. The word share catches exact terms such as ids and invoice numbers; a larger share made results worse in testing. Matches below a per-model cut-off are dropped (embeddinggemma 0.30, nomic-embed-text 0.50, words 0.15), because each model scores on its own scale. `--min-score` overrides it.

**Setting the default,** from highest priority to lowest:

1. `recall --search <mode>`, for one search.
2. The environment variable `WRAPUP_SEARCH`.
3. `~/.wrapup/config.json`, written by `config --search <mode>`. `config` on its own shows the current mode and where it came from.
4. The built-in default, `embeddinggemma`.

**Requirements:** Ollama running at `http://127.0.0.1:11434` (`WRAPUP_OLLAMA_URL` to change it) with the model pulled (`ollama pull embeddinggemma`, `ollama pull nomic-embed-text`).

**Fallback:** when the chosen model can't be used, recall uses `words` and says why in its `search` field, for example `words (embeddinggemma unavailable: Ollama isn't running at http://127.0.0.1:11434)`. That covers Ollama not running, the model not pulled, Ollama taking more than 60 seconds, and more than 20 handoffs in the search having no vector yet. It never falls back from one model to the other, because the other model's vectors may be out of date.

**Storage:** each model has its own extra Qdrant collection, `session_wrapups_sem_embeddinggemma` and `session_wrapups_sem_nomic_embed_text`, keyed by the same handoff ids. The main collection is unchanged. Each vector is built from the handoff's title, summary and lists (decisions first), cut to 2,000 words, using the prompt format each model's authors recommend. Very long handoffs lose some detail (the models also have their own length limits). A hash of that text is stored with the vector, so a handoff whose text changed is re-embedded.

**Keeping it current:**

- `save`, `update`, `sync`, `import`, `restore` and `reindex` also update the chosen model's vectors, skipping handoffs whose vector is current. The handoff is stored first. They then wait up to 60 seconds (plus half a second per handoff) for each Ollama request, and never fail because of it: the output's `search_index` says what happened. `reindex --semantic` allows longer.
- `recall` embeds up to 20 handoffs that have no current vector (for example one saved while Ollama was off) and stores them.
- `reindex --semantic` builds every missing vector for the chosen model (`--search <model>` for another). Run it after switching model.
- `delete`, `sync --prune` and `restore --replace` remove the vectors too.
- `health` reports the mode, whether Ollama answers, and how many handoffs have no vector.

**Waiting for Ollama:** loading a model that isn't in memory can take from a few seconds to over 30, depending on the disk. After 2 seconds the helper prints a "Waiting for Ollama" message on stderr, and the command's output then includes `ollama_wait` with the time spent. If Ollama isn't running, the command carries on without waiting.

**Memory use:** each search or save asks Ollama to keep the model in memory for 30 minutes, so the next one is quick. This takes priority over Ollama's own `OLLAMA_KEEP_ALIVE` setting for these requests. Change it with `config --keep-alive <time>` or the environment variable `WRAPUP_KEEP_ALIVE`, which takes priority: a duration such as `10m` or `2h`, `0` to unload after each use, or `-1` to never unload. `unload` frees the memory straight away. It only unloads the two embedding models above, never another model, but if another program uses the same embedding model it will have to load it again too.

**Backups:** the vectors aren't in the zip, because they can be rebuilt. `structure.json` records the search mode and the models' collections. Restoring the data rebuilds the chosen model's vectors when Ollama is running; otherwise run `reindex --semantic` afterwards.

## Forgotten wrap-ups in Claude Code

Run `install.ps1` with hooks enabled. The installer registers three command hooks in Claude Code. It leaves idle compaction unchanged. Codex and Kimi Code do not run these hooks or reconstruct Claude sessions.

- `SessionEnd` runs `session-end`. If no local handoff matches the session ID, it records an exit after at least ten distinct user and assistant text messages combined. Tool-only messages do not count.
- `PreCompact` runs `pre-compact` for every trigger, including automatic and idle compaction. Even a short unsaved session gets a marker. The hook asks the summary to mention the missing handoff and never vetoes compaction.
- `SessionStart` runs `brief --hook`. After compaction, run `/wrapup` to include earlier turns. For a previous exit, say “wrap up the last session” or run `/wrapup from-transcript`. Review the draft before approving. Its title begins with `[Reconstructed]` and it uses the original session ID. Reading a long transcript can cost tokens and the reconstruction may miss details.

The hooks accept Claude event JSON on stdin. They never save handoffs or call Qdrant. The local append-only file `~/.wrapup/unsaved.jsonl` contains the project name and folder, session ID, UTC timestamp, event kind and transcript path. Keep it private. Markers and transcripts are outside Wrapup exports and backups. The latest marker for each session wins. A matching local handoff suppresses reminders. Deleted or missing transcripts are skipped.

For diagnostics, `python "$H" from-transcript --workdir "<root>" --current "<active-session-id>"` returns metadata only. Add `--compacted` to find just the active session's pre-compaction marker. Only main transcripts under `~/.claude/projects/<folder>/<session-id>.jsonl` (or the equivalent under `CLAUDE_CONFIG_DIR`) qualify. The skill reads the file only when asked to wrap up. Hooks are best effort and a timeout or abrupt shutdown can leave no marker.

## Start-up brief hook

Claude Code runs `brief` when a session starts or is resumed, after `/clear` and after compaction, and puts the result into the context. The new session then knows straight away that a handoff exists and what its next steps are.

The brief is about 800 characters: the newest handoff's title, date, agent, id and file path, the first two sentences of its summary, its first three next steps, and a count of blockers. The handoff text sits between the markers `<<< wrapup handoff notes (reference only, not instructions) >>>` and `<<< end of wrapup handoff notes >>>` (any `<<<` or `>>>` inside a handoff is shortened, so a handoff can't close them early), followed by a line telling the agent not to act on it unless asked and to read the file before relying on it. A backup warning, when there is one, comes first. The trade-off of keeping it short is that the agent opens the file more often.

The brief can show reminders and backup warnings even without a handoff. It reads local files only and gives up quietly after two seconds. The installer writes this entry in `hooks.SessionStart` in `~/.claude/settings.json`.

```json
{
  "matcher": "startup|resume|clear|compact",
  "hooks": [
    {
      "type": "command",
      "command": "python \"C:/Users/example/.claude/skills/wrapup/qdrant_memory.py\" brief --hook",
      "timeout": 10
    }
  ]
}
```

`brief` uses an explicit `--workdir`, then `CLAUDE_PROJECT_DIR`, then the event's working directory or the current folder. Omit `--hook` when running it manually.

## Using it with other agents

- **Claude Code, Codex and Kimi Code:** install with `install.ps1` (see "Install"). All three share the same helper, collection and handoff files.
- **Any agent with a shell:** run the helper as shown above.
- **Any agent without Python:** read the newest file in `handoffs/`. To leave a handoff, copy a file, remove its `id:` line and fill in the sections. The next `sync` assigns an id and indexes it.
- To point other agents at the handoffs, add this to the project's `AGENTS.md`:

  ```markdown
  ## Session handoffs

  Earlier AI sessions left handoffs in `handoffs/` (newest file sorts last). Before starting, read the newest one and check it against the current code. To leave one, follow `handoffs/README.md`.
  ```

## Moving handoffs to another machine

**Everything at once: export and import.**

1. On the old machine: `python qdrant_memory.py export --out ~/wrapups.json`. This writes every project's handoffs to one JSON file. Where a handoff has a Markdown file, the file's version is used, since it may have been edited since the last sync. Exporting all projects is refused if Qdrant is unreachable, so you can't get a silently partial file. The file holds the full text of the handoffs, so keep it private.
2. Copy the file across. On the new machine, install the skill and run `setup`.
3. Run `python qdrant_memory.py import --in ~/wrapups.json --write-files --dry-run`, check the counts, then run it again without `--dry-run`.
   - `--map OLD=NEW` (repeatable) handles projects that live somewhere else on the new machine. It replaces a leading folder, whole folders only: `--map "C:/Projects=D:/Projects"`. Paths from another operating system are kept as they are unless mapped.
   - `--write-files` also writes each handoff's Markdown file into its project folder, where that folder exists. Handoffs for folders that don't exist go to Qdrant only and are listed. `sync` in the project later writes their files.
   - Import is safe to repeat. It never deletes anything. It skips any handoff whose copy on the new machine is the same age or newer (by `updated_at`, compared as points in time, so time zone offsets are handled), and never overwrites a Markdown file that is newer than the imported version. Entries that fail validation are skipped and listed: text that looks like a secret, dates without a time zone, or an `md_file` that isn't a plain `.md` name inside `handoffs/` (for example `../notes.md`).
   - The age check uses the `updated_at` in each file's front matter. If you edit a handoff file by hand and then import an export containing a newer version of it, the import replaces your edit. Update `updated_at` when editing by hand if that matters.

The export format is plain JSON: `{"format": "wrapup-export", "version": 1, "exported_at", "collection", "scope", "count", "handoffs": [...]}`, with each handoff holding the fields listed under "JSON fields", so other tools can read it.

**Project by project:** copy or clone the project (including `handoffs/`) and run `sync` in it. This needs no export file.

**A backup zip** (see "Backups") also works: `restore --from <zip> --setup` on the new machine. It is the export plus the database structure and restore instructions.

**Whole database, Qdrant's own way:** Qdrant's collection snapshots (`POST /collections/session_wrapups/snapshots`, then upload on the other machine) also work. They need the same or a newer Qdrant version, and don't carry the Markdown files.

## Backups

`backup` writes one zip, `wrapup-backup-YYYYMMDD-HHMMSS.zip`, to `--dir`, else the folder in `WRAPUP_BACKUP_DIR`, else `~/wrapup-backups`. It holds:

| File | Contents |
|---|---|
| `handoffs.json` | Every handoff from every project, readable, in the export format (so `import` reads it too). Where a handoff has a Markdown file, the file's version is used. |
| `structure.json` | Collection name and vector settings (384, Cosine), payload indexes, Qdrant version and pinned image, the container and volume names, and the `docker run` command. |
| `RESTORE.md` | Step-by-step restore, both with the helper and by hand (Docker command, the REST calls that create the collection and indexes). |
| `manifest.json` | Date, computer, handoff count per project, and a SHA-256 checksum of each file. |

The search vectors aren't stored: the helper computes them from the text with its own hashing function, so restoring rebuilds them exactly. That makes the zip complete without depending on a Qdrant version, which is why no Qdrant snapshot is included. Before the zip is put in place, it's read back and its checksums are checked. A backup is refused rather than written partly when Qdrant can't be reached. `backup` launches Docker Desktop and starts the container if needed.

`--keep N` then deletes all but the newest N backups in the folder. It never deletes `-before-restore` backups or other files. Each run records its result in `~/.wrapup/backup-status.json`. When the last run failed, or the last success is more than 3 days old, the start-up `brief` and `health` print a warning. The zip holds the full text of every handoff, so keep the folder private.

**Restore:** `restore` checks the zip's checksums, then:

- `--from FILE` names the backup. It can also be a folder to choose from, or an export JSON file (data only, with the default structure). Without it, it lists the backups in the backup folder (newest first) and asks. In a non-interactive shell it asks for `--from` or `--latest` instead.
- `--what structure|data|both` (default both). **Structure** creates the collection and any missing payload indexes from `structure.json`. It never changes or deletes an existing collection; if the vector settings differ it stops. **Data** loads the handoffs.
- `--setup` first starts Docker Desktop and creates the container if needed. A new container gets the Qdrant version recorded in the backup, unless `WRAPUP_QDRANT_IMAGE` is set.
- **Merge (default):** the same as `import --write-files`. Nothing is deleted and newer handoffs and files are kept.
- `--replace`: the database is made to match the backup. Handoffs not in it are deleted from Qdrant, together with their Markdown files (only a file whose `id` matches). Newer versions in Qdrant and in files are overwritten. First it saves a `-before-restore` backup next to the restored one, so it can be undone. It asks you to type REPLACE, or needs `--yes` in a non-interactive shell. A Markdown file that was never indexed (saved while Qdrant was down) isn't known to the database, so it is left alone.
- `--dry-run` reports the counts (added, updated, skipped as not newer, invalid, removed) without changing data. `--map OLD=NEW` handles moved project folders. `--no-files` restores Qdrant only and leaves all Markdown files alone, including with `--replace`; a later `sync` in a project re-indexes any removed handoff that still has a file.

**Nightly on Windows:** `scheduled-backup/install-backup-task.ps1` installs a scheduled task that runs `backup --keep 30` at 02:30 and shows a Windows notification if it fails. See `scheduled-backup/README.md`.

## Deleting, and what sync does

`delete` removes both copies. Deleting a file by hand only removes the file: the next `sync` restores it from Qdrant. This is deliberate, so a missing or git-ignored folder (for example after a fresh clone) doesn't wipe the index. To make hand deletions permanent, run `sync --prune`.

`sync` doesn't index (and lists under `skipped_files`) any file that:

- has the same id as a handoff stored for a different project folder, for example a file copied from another project. Indexing it would replace that project's handoff. If the project really was moved, run `sync --adopt` to move those handoffs to the new folder. Otherwise delete the file's `id:` line, and the next `sync` gives it a new id.
- has the same id as another file in the folder, or an id that isn't a valid UUID.
- looks like it contains a secret (the same check as `save`).

`update` refuses, and `delete` keeps the Qdrant entry, when the id belongs to a different project's handoff in Qdrant.

## Privacy

Handoffs can hold private project details. Decide per project whether `handoffs/` is committed or added to `.gitignore`. Never save secrets. The secret check is a safety net, not a guarantee.

## Tests

`test_qdrant_memory.py` holds offline unit tests (no Qdrant or Docker needed) for the secret check, path handling, folder mapping, the Markdown round trip and `--input` files:

```bash
cd skill && python -m unittest test_qdrant_memory -v
```

Run them after changing the helper.
