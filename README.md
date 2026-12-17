# MemAtoms

Shared memory for every coding agent on a Mac — **Claude Code**, **Antigravity**, **OpenAI Codex CLI**, **Gemini CLI**, **Cursor**, **Windsurf**, and any **MCP-compatible agent**.

- **Sessions start informed** — the project's latest handoff, recent decisions, memory notes and recent sessions are loaded at start.
- **No context cliff** — near a full context window you see the context numbers (tokens used, window, model, where the window size
  came from). After you check them, `++` then `++ok` moves the work to a fresh session that receives a handoff *and* your request; the
  old session closes. No new session starts without your `++ok`.
- **Sessions know about each other** — each prompt lists the other running sessions and what they are doing, so work is not mixed up;
  editing a file another running session changed gives a warning.
- **Small, searchable archive** — every conversation (your words and Claude's replies, not tool output) is compressed and indexed:
  202 MB of transcripts became a 2.2 MB archive in testing. Search works for English, Hindi, Odia, Tamil and other scripts.
- **Quick cited answers** — `/ask why did we switch to WAL mode` in any Claude session: a Haiku subagent (side-bar, inside the session, no API key)
  answers from all past conversations and notes only; its quotes are checked against the source and highlighted. Without a model:
  `umem.py ask <words>` (CLI) or the web view's Ask box show the best passages.
- **Other projects on demand** — each folder loads its own memory (git worktrees automatically share memory with their parent repository);
  `umem.py recall <project> [words]` pulls another project's handoff, decisions, memory and live sessions, and the prompt hook points
  to it when a prompt names another project or past work.
- **Web view** — http://127.0.0.1:8791 shows a **Workspaces & Worktrees** sidebar (with live git branches, subdirectories, and
  Live / 7d / Hide scratch filters), sessions as atoms, and the links between them (handoffs, shared files, shared topics, worktrees),
  plus workspace-scoped Search / Ask and per-session touched files.

![MemAtoms web view](docs/web-view.png)

## Quick start

```sh
git clone https://github.com/REDFLAG-bugs/mematoms.git ~/Documents/mematoms

# Pick your agent (or run `auto` to detect & configure every installed agent):
sh ~/Documents/mematoms/scripts/install-agent.sh auto        # auto-detect installed agents
sh ~/Documents/mematoms/scripts/install-agent.sh cursor      # Cursor only (hooks + MCP)
sh ~/Documents/mematoms/scripts/install-agent.sh codex       # OpenAI Codex CLI only
sh ~/Documents/mematoms/scripts/install-agent.sh gemini      # Gemini CLI only
sh ~/Documents/mematoms/scripts/install-agent.sh windsurf    # Windsurf Cascade only (hooks + MCP)
sh ~/Documents/mematoms/scripts/install-agent.sh claude      # Claude Code (or sh scripts/install.sh)
sh ~/Documents/mematoms/scripts/install-agent.sh mcp         # Any other MCP agent (VS Code Copilot, Cline, Zed, OpenCode…)

# Optional web view (Dracula dark / Light torch toggle):
sh ~/Documents/mematoms/scripts/start-web.sh                 # -> http://127.0.0.1:8791
```

Requirements: macOS, `/usr/bin/python3` (3.9+). No Claude Code or `jq` required for non-Claude agents (`install-agent.sh` uses Python stdlib only and resolves absolute paths automatically). New sessions use it automatically.

## Documents

| Document | For |
|---|---|
| [docs/GUIDE.md](docs/GUIDE.md) | What it does, everyday use, settings, where files are, limits |
| [docs/AGENTS.md](docs/AGENTS.md) | Multi-agent setup (Claude, Antigravity, Codex, Gemini CLI, Cursor, Windsurf, universal MCP server) |
| [docs/RECOVERY.md](docs/RECOVERY.md) | What can go wrong, how to turn things off, how to recover |
| [docs/TESTING.md](docs/TESTING.md) | How it was tested (7 test agents, 111 findings), what was fixed, known limits |
| [docs/test-reports/](docs/test-reports/) | The seven full test reports |

## Layout

```
src/        umem.py (core hooks + CLI), umem_agent.py (universal multi-agent hook & transcript adapter), umem_mcp.py (zero-dependency MCP server), umem_web.py + umem_web.html (web view), d3.v7.9.0.min.js (bundled, ISC licence)
config/     settings.hooks.json (Claude Code hooks), agents/ (Codex, Gemini CLI, Cursor, Windsurf, Antigravity, MCP configs), projects.example.json, CLAUDE.global.example.md, web-view login item template
scripts/    install-agent.sh (universal installer: auto/cursor/codex/gemini/windsurf/antigravity/claude/mcp), install.sh, uninstall.sh, start-web.sh, stop-web.sh
tests/      harness.py (sandboxed test runner + real-file guard), regression.py (65 checks), benchmark.py (reproducible perf & compression suite), make_fixture.py, agents/A–G (original tests)
docs/       guide, recovery, testing, test reports
```

## Benchmarks

Measured with `python3 tests/benchmark.py` (isolated synthetic sandbox: **100 sessions, 10,000 messages**, Apple Silicon macOS arm64, Python 3.9.6, zero external dependencies):

| Metric | Measured Result | Notes |
|---|---|---|
| **Storage compression** | **11.34 MB → 2.21 MB** (`5.1×` raw → DB) | 2.54 MB extracted text → **0.14 MB** LZMA blobs (`18.7×`); DB includes full FTS5 index |
| **Ingest throughput** | **3,670 msgs/s** (`2.72 s` for 10,000 msgs) | Extracts user/assistant text, redacts token secrets, compresses, and indexes |
| **FTS5 search (10k msgs)** | **3.2–4.7 ms** p50 (`6.7–9.7 ms` p95) | Tested across single-word, exact phrase, project-scoped, and Unicode/Indic (`हिंदी`) queries |
| **Hook latency (cold subprocess)** | **56.6–79.6 ms** p50 | `cursor session-start` 56.6 ms · `pre-tool` 59.4 ms · `post-tool` 63.9 ms · `prompt` 75.2 ms · `session-start` 79.6 ms |
| **MCP server (`umem_mcp.py`)** | **0.53–7.92 ms** p50 | Persistent stdio JSON-RPC 2.0: `memory_note` 0.53 ms · `memory_status` 0.60 ms · `memory_search` 6.38 ms · `memory_ask` 7.92 ms |
| **Context efficiency** | **≤ 9,000 chars** start · **3,095 chars** ask | `SessionStart` hard-capped (8,765 chars measured); `ask` retrieves top excerpts (`819×` smaller than full archive) in 11.3 ms with 0 LLM calls |
| **Web graph (`/api/graph`)** | **147.1 ms** cold · **6.65 ms** p50 warm | 102 nodes, 268 links (TF-IDF cosine + files + worktrees + handoffs) |

Reproduce on your own machine:

```sh
python3 tests/benchmark.py              # default: 100 sessions × 100 msgs
python3 tests/benchmark.py --json       # machine-readable JSON output
```

## Run the tests

```sh
cd ~/Documents/mematoms
python3 tests/make_fixture.py                 # synthetic fixtures (no personal data)
python3 tests/harness.py guard snapshot       # fingerprint your real files
python3 tests/harness.py setup reg            # sandbox with its own HOME, fake claude / osascript
python3 tests/harness.py py reg tests/regression.py
python3 tests/harness.py guard verify         # proves the tests did not touch your real setup
```

## Privacy

Everything stays on your Mac. The archive (`~/.claude/unified_memory/conversations.db`, readable only by you) holds your messages and
Claude's replies, including anything you paste. This repository contains code, documents and tests only — no conversations.
