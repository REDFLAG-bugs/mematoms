# MemAtoms — user guide (simple English)

MemAtoms gives every coding-agent session on your Mac a shared memory. Sessions start with what earlier sessions learned, hand their
work to a new session before their context runs out, know what other running sessions are doing, and keep a small, searchable archive
of every conversation. A local web page shows all sessions as "atoms" and the links between them.

## 1. What it does

| Feature | What you see | When it runs |
|---|---|---|
| **Start with memory** | A new session gets the start of the latest handoff (with its full path, to read), the newest decision headings, the memory pointer and recent sessions. Kept under 9,000 characters (`start_chars`): Claude Code shows larger hook text only as a 2 KB preview | Every session start (any folder) |
| **Context meter** | Each prompt carries a line like `Context 573k used of a 1000k window (57%); model claude-opus-5-5; window size from projects.json …` that Claude can see; you see it at 75 % / 90 % and after `++` | Every prompt |
| **Early handoff** | At 90 % full (or 75 % for a big task) you are shown the context numbers once; nothing moves. `++ <request>` shows the numbers again and waits; `++ok` writes the handoff, opens a new terminal window with the handoff **and your request**, and closes the old session; `++no` cancels | Every prompt |
| **Context-full handoff** | When Claude Code itself compacts the conversation, a handoff is written and the numbers are shown; no new session starts and the session is not closed | When auto-compact starts |
| **Other sessions** | Each prompt lists the other running sessions and what they are doing, so Claude does not mix their work into yours | Every prompt |
| **Edit warning** | Before Claude edits a file another running session changed in the last 3 hours, it gets a warning | Before Edit / Write |
| **Archive** | Every conversation (your messages and Claude's replies, not tool output) is compressed and indexed for search | Every prompt and at session end |
| **Web view** | http://127.0.0.1:8791 — sessions as atoms, arcs where context is shared, search, full conversations | While the web server runs |

It works in every folder. A "project" is found this way: a folder you registered in `projects.json` (the longest match wins), otherwise
the git repository root (with git worktrees resolved to their parent repository via `git rev-parse --git-common-dir`), otherwise the
folder you started in. Sessions in `~/projects/my-app`, `~/projects/my-app/src`, and `.claude/worktrees/*` therefore share one memory.

## 2. Install

```sh
git clone https://github.com/REDFLAG-bugs/mematoms.git ~/Documents/mematoms
sh ~/Documents/mematoms/scripts/install-agent.sh auto  # configures every detected agent
sh ~/Documents/mematoms/scripts/start-web.sh           # optional: web view on http://127.0.0.1:8791
```

Needs: macOS, `/usr/bin/python3` (3.9 is fine), `jq`, Claude Code. New sessions pick the hooks up; restart running sessions.

To start the web view at login, use `config/com.example.umem-web.plist` (instructions inside the file).

## 3. Everyday use

- **Nothing to do.** Work as usual; memory, archive and awareness run on their own.
- **Move to a fresh session now:** start your prompt with `++`, for example `++ re-run the benchmark on all sets`. You see the context
  numbers and the window size with its source. Send `++ok` to go ahead (`++no` to stay). You get a new window that already has the
  handoff and runs your request.
- **Search old conversations** (from any terminal or ask Claude to run it):
  ```sh
  python3 ~/.claude/hooks/umem/umem.py search "WAL mode"           # words, "exact phrase", OR, NOT, prefix*
  python3 ~/.claude/hooks/umem/umem.py search tokenizer -p my-app -r user
  python3 ~/.claude/hooks/umem/umem.py show a1b2c3d4 0 20          # session id prefix, first message, count
  python3 ~/.claude/hooks/umem/umem.py sessions                    # list sessions
  python3 ~/.claude/hooks/umem/umem.py stats                       # archive size
  ```
- **Quick answer from all conversations and notes — `/ask <question>` in any Claude session.** It works like a side-bar: a small
  Haiku subagent runs inside your session (no separate process, no API key, counted in your normal Claude plan usage), so your main
  conversation is not filled with search results. The subagent:
  1. runs `umem.py ask --sources "<question>"`: the 10 best archived messages and 3 best note sections (secrets removed);
  2. writes a short answer from those sources only;
  3. runs `umem.py cite` to check each quote against the source text; quotes that are not found are dropped, the rest come back
     with the responsible words in **bold** and the session id / message number.
  Measured on this Mac for "why WAL mode": 12.9 s, 3 tool calls, 3 of 3 quotes verified.
- Without any model (instant, nothing sent anywhere):
  ```sh
  python3 ~/.claude/hooks/umem/umem.py ask why WAL mode            # best passages, query words highlighted
  python3 ~/.claude/hooks/umem/umem.py ask -p my-app cache size    # only one project
  python3 ~/.claude/hooks/umem/umem.py ask -m haiku why WAL mode   # optional: a separate `claude -p` call writes the answer
  ```
- **Another project's memory** (`recall`): each folder's sessions start with that folder's own handoff, decisions and memory. When you
  need another project's, Claude (or you) runs:
  ```sh
  python3 ~/.claude/hooks/umem/umem.py recall                      # list projects in the unified memory
  python3 ~/.claude/hooks/umem/umem.py recall my-app auth          # its handoff, decisions, memory, sessions, live sessions + matches
  ```
  The prompt hook adds a one-line pointer to `recall` when a prompt names another project (by name or a path inside it), and to `ask`
  when a prompt refers to past work ("last time", "we decided", "previous session"). Live sessions of that project are listed; Claude can
  ask one directly with ListAgents + SendMessage.
- **Web view:** open http://127.0.0.1:8791.
  - **Workspaces & Worktrees sidebar:** browse workspaces grouped by parent repository, with active git worktrees (and branch badges)
    and subdirectories underneath. Click any workspace, worktree, or directory to focus the graph, or filter with **Live**, **7d**,
    and **Hide scratch**.
  - **Graph & Inspector:** click an atom to see its workspace, worktree, branch, directory, touched files, handoffs, and messages.
    Type in the search box to light up matching atoms (scoped to the selected workspace); press Enter (or **Ask**) for the best passages
    (no model call; query words highlighted); clicking a source opens the conversation at that message. Tick / untick arc types
    (`Handoff`, `Same files`, `Topics`, `Worktree`, `Sequence`) in the legend, or use **Fit view** / **Sidebar** in the toolbar.

## 4. Settings

`~/.claude/unified_memory/projects.json`:

| Key | Meaning | Default |
|---|---|---|
| `projects` | Folders with their own handoff / decision files (`root`, `name`, `handoff_globs`, `auto_handoff_dir`, `decisions`) | — |
| `handoff_at` | Warn on any real prompt at this fraction of the smallest full-window auto-compaction seen for the model (`compactions.jsonl`), or of the window if lower | 0.90 |
| `handoff_tokens` / `long_task_tokens` | Optional fixed warning points in tokens (the lower value wins) | not set |
| `start_chars` | Size cap of the session-start text (kept within 2,000-9,500; Claude Code's inline limit measured between 9,450 and 10,278 characters) | 9000 |
| `long_task_at` | Same, for a long-looking request | 0.75 |
| `ask_model` | Model for a separate `claude -p` answer in the CLI / web view (`none` = no model call) | none |
| `handoff_model` | Model that writes handoffs (`sonnet`, or `haiku` for faster, shorter ones) | sonnet |
| `context_windows` | Window size per model-name prefix, plus `default` (an assumption: Claude Code does not report its window) | Opus / Sonnet / Fable 5: 1,000,000; other: 200,000 |
| `confirm_new_session` | `true`: no new session without `++ok`; auto-compact writes a handoff only. `false`: the older automatic move | true |

Switches (set before starting `claude`, e.g. `UMEM_OFF=1 claude`):

| Variable | Effect |
|---|---|
| `UMEM_OFF=1` | All memory hooks silent for that session |
| `UMEM_EARLY_HANDOFF=0` | Keep the meter, never hand off early |
| `UMEM_NEW_SESSION=0` | Write handoffs but do not open new windows |
| `UMEM_KILL=0` | Do not close the old session after a handoff |
| `UMEM_WINDOW=<tokens>` | Force the context window size |
| `UMEM_PROMPT_GUARD=0` | No per-prompt grounding / awareness text |

## 5. Where things are

| Path | What |
|---|---|
| `~/.claude/hooks/umem/` | `umem.py` (hooks + command line), `umem_web.py` + `umem_web.html` (web view) |
| `~/.claude/unified_memory/conversations.db` | Compressed conversations, search index, running sessions, edited files, handoffs |
| `~/.claude/unified_memory/projects/<project>/` | Handoffs (`handoffs/`), compressed raw text (`raw/*.txt.xz`), `sessions.log`, `notes.md` |
| `~/.claude/unified_memory/PROJECTS.md` | All projects, most recent first |
| `~/.claude/unified_memory/hook.log` | Errors and handoff events |
| `~/.claude/CLAUDE.md` | Instructions every session reads (explains all of the above to Claude) |

## 6. Limits to know

- A handoff takes about a minute: a separate Claude call writes the summary (71 s for an 80,000-character conversation in testing).
- New windows open only in Terminal.app and iTerm. In other apps (VS Code, the desktop app) the handoff is written but the session stays open.
- The archive keeps your words and Claude's replies in compressed form. Token-shaped secrets (hf_, ghp_, github_pat_, sk-, AKIA, xox,
  JWTs, `Bearer …`, private key blocks, `user:password@` in URLs) are replaced with `[redacted]` before anything is stored: archive, raw
  text, handoffs, live tasks, pending requests (since M8/M9; `umem.py redact-archive` cleans older data). `key = value` forms
  (`password: …`, `"api_key": "…"`) are redacted only in text that leaves the archive (`/ask`, web, model calls), because that rule also
  hits ordinary text. Claude Code's own transcripts in `~/.claude/projects/` still hold what you pasted.
- Auto-compaction points are recorded in `~/.claude/unified_memory/compactions.jsonl` with the minutes since the last reply. Two kinds were
  seen: full window (Opus 5.5 at 967,060 / 973,009 tokens, Fable 5.2 at 966,975; 1-4 min after the last reply) and idle (55-58 min
  without a reply, 265,477-835,066 tokens; 9 cases). The warning uses full-window ones only (~870k); idle ones give a note.
- `/ask` and `ask -m` give the model only the redacted excerpts (about 15,000 characters). The
  secret filter covers common token shapes (hf_, ghp_, github_pat_, sk-, AKIA, xox, private keys, `token=` / `password:` …), not every
  possible secret. Answers come only from what was archived (your prompts and Claude's replies, not tool output).
- One early handoff per session: a second prompt sent while the first handoff is being written is refused (it used to open a second window).
- The context window per model is set in `projects.json`; Claude Code does not report it. Opus 5.5 ran to 766k without compaction in one
  session, but another Opus 5.5 session was auto-compacted at 206k (2026-10-29, cause not recorded), so the meter can be wrong; check it.

See `docs/TESTING.md` for the 7-part test and `docs/RECOVERY.md` for what can go wrong and how to fix it.
