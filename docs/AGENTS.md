# MemAtoms — Multi-Agent Integration Guide

MemAtoms is **agent-agnostic**: every coding agent on your machine shares the same unified store (`~/.claude/unified_memory/conversations.db`, `PROJECTS.md`, handoffs, and per-project `notes.md`).

There are two ways to connect any agent:

1. **Native Lifecycle Hooks (`src/umem_agent.py`)** — automatic context injection at session start, live-session awareness, file-edit collision warnings, and transcript archiving.
2. **Universal MCP Server (`src/umem_mcp.py`)** — zero-dependency stdio JSON-RPC 2.0 MCP server that works with **every MCP-capable agent** (Cline, Roo Code, OpenCode, VS Code Copilot, Zed, Continue, Claude Desktop, Antigravity, Cursor, Codex, Gemini CLI, Windsurf).

---

## Supported Agents Matrix

| Agent | Hook Config File | Hook Events Mapped | Context Injection Protocol (`stdout`) | Transcript Ingest (`ingest-all`) | Config Template |
|---|---|---|---|---|---|
| **Claude Code** | `~/.claude/settings.json` | `SessionStart`, `UserPromptSubmit`, `PreCompact`, `PreToolUse`, `PostToolUse`, `SessionEnd` | `{"hookSpecificOutput": {"hookEventName": ..., "additionalContext": ...}}` | `~/.claude/projects/*/*.jsonl` | [settings.hooks.json](../config/settings.hooks.json) |
| **Antigravity** | `~/.gemini/config/plugins/memory-atoms/hooks.json` | `SessionStart`, `PreInvocation`, `PostToolUse`, `Stop` | `{"injectSteps": [{"systemMessage": {"systemMessage": ...}}]}` | `~/.gemini/antigravity*/brain/*/.system_generated/logs/transcript*.jsonl` | [antigravity.hooks.json](../config/agents/antigravity.hooks.json) |
| **OpenAI Codex CLI** | `~/.codex/hooks.json` (or `.codex/hooks.json`) | `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop` | `{"hookSpecificOutput": {"hookEventName": ..., "additionalContext": ...}}` | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` | [codex.hooks.json](../config/agents/codex.hooks.json) |
| **Gemini CLI** | `~/.gemini/settings.json` (or `.gemini/settings.json`) | `SessionStart`, `BeforeAgent`, `BeforeTool`, `AfterTool`, `SessionEnd` | `{"hookSpecificOutput": {"additionalContext": ...}}` | MCP / generic JSONL | [gemini.settings.hooks.json](../config/agents/gemini.settings.hooks.json) |
| **Cursor** | `~/.cursor/hooks.json` (or `.cursor/hooks.json`) | `sessionStart`, `beforeSubmitPrompt`, `afterFileEdit`, `stop` | `{"additional_context": ...}` (`sessionStart`), `{"continue": true}` (`beforeSubmitPrompt`) | MCP / generic JSONL | [cursor.hooks.json](../config/agents/cursor.hooks.json) |
| **Windsurf Cascade** | `~/.codeium/windsurf/hooks.json` (or `.windsurf/hooks.json`) | `pre_user_prompt`, `pre_write_code`, `post_write_code`, `post_cascade_response` | `{}` (pair with MCP server for context retrieval) | MCP / generic JSONL | [windsurf.hooks.json](../config/agents/windsurf.hooks.json) |
| **Any MCP Agent** | Agent's `mcp.json` / MCP settings | N/A — agent calls tools directly | Stdio JSON-RPC 2.0 MCP | `memory_note` + shared archive | [mcp.json](../config/agents/mcp.json) |

---

## Quick Install (Zero Claude Dependency)

Even if you **only** use Cursor, Codex, Gemini CLI, Windsurf, or another MCP editor (with no Claude Code or `jq` installed), run one command:

```sh
sh ~/Documents/mematoms/scripts/install-agent.sh auto        # detects every installed agent on your Mac
# or pick one:
sh ~/Documents/mematoms/scripts/install-agent.sh cursor      # configures ~/.cursor/hooks.json + ~/.cursor/mcp.json
sh ~/Documents/mematoms/scripts/install-agent.sh codex       # configures ~/.codex/hooks.json + ingests ~/.codex/sessions
sh ~/Documents/mematoms/scripts/install-agent.sh gemini      # configures ~/.gemini/settings.json
sh ~/Documents/mematoms/scripts/install-agent.sh windsurf    # configures ~/.codeium/windsurf/hooks.json + mcp_config.json
sh ~/Documents/mematoms/scripts/install-agent.sh mcp         # prints ready-to-paste MCP JSON with your real absolute path
```

`install-agent.sh` backs up any existing config file before editing, resolves your real `$HOME` absolute path (avoiding unexpanded `~` failures in non-shell JSON runners like Cursor/Windsurf/MCP), and initializes `conversations.db` so `http://127.0.0.1:8791` works immediately even with 0 prior sessions.

---

## 1. Universal Hook Adapter (`umem_agent.py`)

After running `sh scripts/install.sh`, `umem_agent.py` is installed at `~/.claude/hooks/umem/umem_agent.py`.

```sh
# Hook invocation (reads JSON on stdin, emits agent-native JSON on stdout, always exits 0)
/usr/bin/python3 ~/.claude/hooks/umem/umem_agent.py <agent> <session-start|prompt|pre-tool|post-tool|stop>

# Archive transcripts from all supported agents on this Mac (Claude + Antigravity + Codex)
/usr/bin/python3 ~/.claude/hooks/umem/umem_agent.py ingest-all
/usr/bin/python3 ~/.claude/hooks/umem/umem_agent.py ingest-all --agent codex
```

Supported `<agent>` values: `claude`, `antigravity`, `codex`, `gemini`, `cursor`, `windsurf`, `generic`.

### Notes on Agent Hook Protocols
- **Stdout is reserved for JSON:** Never print plain text to `stdout` in a hook command; errors are written to `~/.claude/unified_memory/hook.log`.
- **Cursor:** Does not support spaces in unquoted script paths; `sessionStart` supports `additional_context`, while `beforeSubmitPrompt` returns `{"continue": true, "permission": "allow"}`.
- **Gemini CLI:** Expects timeouts in milliseconds (`20000` = 20s) and `{"hookSpecificOutput": {"additionalContext": "..."}}`.
- **Windsurf Cascade:** Supports command arrays (`["/usr/bin/python3", ...]`) and pairs cleanly with `umem_mcp.py` for querying past sessions.
- **Generic / Custom Agents:** Pass `{ "session_id": "...", "cwd": "...", "prompt": "...", "file_path": "...", "transcript_path": "..." }` on `stdin` to `umem_agent.py generic <event>` and read `{"ok": true, "context": "..."}` from `stdout`.

---

## 2. Universal MCP Server (`umem_mcp.py`)

For **any agent** that supports the Model Context Protocol (MCP), add `umem_mcp.py` to your agent's MCP config (replace `YOUR_USER` with your macOS username):

```json
{
  "mcpServers": {
    "mematoms": {
      "command": "/usr/bin/python3",
      "args": ["/Users/YOUR_USER/.claude/hooks/umem/umem_mcp.py"]
    }
  }
}
```

### Exposed MCP Tools
| Tool | Purpose |
|---|---|
| `memory_status(cwd)` | Loads the project's latest handoff, recent decisions, recent sessions, and live sibling sessions. |
| `memory_search(query, project?, role?, limit?)` | Full-text (FTS5) search across all archived sessions from every agent. |
| `memory_ask(question, project?)` | Retrieves top redacted excerpts from past conversations and project notes (no model call). |
| `memory_recall(target?, words?)` | Loads another project's memory on demand (or lists all projects if `target` is empty). |
| `memory_note(cwd, title, body)` | Appends a redacted `### <title>` decision/note entry to the project's `notes.md`. |
