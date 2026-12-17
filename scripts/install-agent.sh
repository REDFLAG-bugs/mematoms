#!/bin/sh
# Universal installer for Memory Atoms — works for Cursor, Codex, Gemini CLI, Windsurf, Antigravity, Claude Code, or any MCP agent.
# Safe to run again (idempotent; backs up every modified config file before editing).
#
# Usage:
#   sh scripts/install-agent.sh cursor       # Cursor hooks (~/.cursor/hooks.json) + MCP (~/.cursor/mcp.json)
#   sh scripts/install-agent.sh codex        # OpenAI Codex CLI hooks (~/.codex/hooks.json) + ingest Codex sessions
#   sh scripts/install-agent.sh gemini       # Gemini CLI hooks (~/.gemini/settings.json)
#   sh scripts/install-agent.sh windsurf     # Windsurf Cascade hooks (~/.codeium/windsurf/hooks.json) + MCP snippet
#   sh scripts/install-agent.sh antigravity  # Antigravity hooks + ingest Antigravity sessions
#   sh scripts/install-agent.sh claude       # Claude Code hooks (~/.claude/settings.json) + ingest Claude sessions
#   sh scripts/install-agent.sh mcp          # Print ready-to-paste MCP server config with your absolute path
#   sh scripts/install-agent.sh auto         # Auto-detect installed agents on this machine and install for each
set -e

TARGET="${1:-auto}"
HERE=$(cd "$(dirname "$0")/.." && pwd)
DEST="$HOME/.claude/hooks/umem"
STORE="$HOME/.claude/unified_memory"
PY="${PYTHON:-/usr/bin/python3}"
[ -x "$PY" ] || PY=$(command -v python3)

if [ -z "$PY" ]; then
  echo "python3 (3.9+) is required." >&2
  exit 1
fi

mkdir -p "$DEST" "$STORE"
cp "$HERE/src/umem.py" "$HERE/src/umem_agent.py" "$HERE/src/umem_mcp.py" \
   "$HERE/src/umem_web.py" "$HERE/src/umem_web.html" "$HERE/src/d3.v7.9.0.min.js" "$DEST/"
[ -f "$STORE/projects.json" ] || cp "$HERE/config/projects.example.json" "$STORE/projects.json"

# Initialize conversations.db so the web view works immediately even with 0 prior sessions
"$PY" -c "import sys; sys.path.insert(0, '$DEST'); import umem; umem.db().close()"

"$PY" - "$TARGET" "$HERE" "$DEST" <<'PYEOF'
import datetime, json, os, shutil, subprocess, sys

target = sys.argv[1].lower()
here = sys.argv[2]
dest = sys.argv[3]
home = os.path.expanduser("~")
py = sys.executable
agent_py = os.path.join(dest, "umem_agent.py")
mcp_py = os.path.join(dest, "umem_mcp.py")
stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")


def load_json(path, default):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        shutil.copy2(path, f"{path}.bak_memory_atoms_{stamp}")
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def is_umem_entry(entry):
    return "umem_agent.py" in json.dumps(entry) or "umem/umem.py" in json.dumps(entry)


def merge_hooks_dict(existing_hooks, new_hooks):
    hooks = dict(existing_hooks or {})
    for ev, entries in new_hooks.items():
        cur = [e for e in (hooks.get(ev) or []) if not is_umem_entry(e)]
        hooks[ev] = cur + entries
    return hooks


def merge_mcp_file(path):
    cfg = load_json(path, {})
    servers = dict(cfg.get("mcpServers") or {})
    servers["mematoms"] = {"command": py, "args": [mcp_py]}
    cfg["mcpServers"] = servers
    save_json(path, cfg)


def install_cursor():
    hooks_path = os.path.join(home, ".cursor", "hooks.json")
    cfg = load_json(hooks_path, {"version": 1, "hooks": {}})
    cfg.setdefault("version", 1)
    new_hooks = {
        "sessionStart": [{"command": f"{py} {agent_py} cursor session-start"}],
        "beforeSubmitPrompt": [{"command": f"{py} {agent_py} cursor prompt"}],
        "afterFileEdit": [{"command": f"{py} {agent_py} cursor post-tool"}],
        "stop": [{"command": f"{py} {agent_py} cursor stop"}],
    }
    cfg["hooks"] = merge_hooks_dict(cfg.get("hooks"), new_hooks)
    save_json(hooks_path, cfg)
    mcp_path = os.path.join(home, ".cursor", "mcp.json")
    merge_mcp_file(mcp_path)
    print(f"[cursor] Installed hooks -> {hooks_path} and MCP server -> {mcp_path}")


def install_codex():
    hooks_path = os.path.join(home, ".codex", "hooks.json")
    cfg = load_json(hooks_path, {"hooks": {}})
    def entry(ev, timeout, matcher=None):
        cmd = f'f="{agent_py}"; [ -f "$f" ] && {py} "$f" codex {ev}; exit 0'
        obj = {"hooks": [{"type": "command", "command": cmd, "timeout": timeout}]}
        if matcher:
            obj["matcher"] = matcher
        return [obj]
    new_hooks = {
        "SessionStart": entry("session-start", 20),
        "UserPromptSubmit": entry("prompt", 10),
        "PreToolUse": entry("pre-tool", 10, "Edit|Write|NotebookEdit|apply_patch"),
        "PostToolUse": entry("post-tool", 10, "Edit|Write|NotebookEdit|apply_patch"),
        "Stop": entry("stop", 15),
    }
    cfg["hooks"] = merge_hooks_dict(cfg.get("hooks"), new_hooks)
    save_json(hooks_path, cfg)
    print(f"[codex] Installed hooks -> {hooks_path}")
    subprocess.run([py, agent_py, "ingest-all", "--agent", "codex"], check=False)


def install_gemini():
    settings_path = os.path.join(home, ".gemini", "settings.json")
    cfg = load_json(settings_path, {})
    def entry(name, ev, timeout, matcher="*"):
        return [{
            "matcher": matcher,
            "hooks": [{"name": name, "type": "command", "command": f"{py} {agent_py} gemini {ev}", "timeout": timeout}],
        }]
    new_hooks = {
        "SessionStart": entry("memory-atoms-session-start", "session-start", 20000, ""),
        "BeforeAgent": entry("memory-atoms-prompt", "prompt", 10000, "*"),
        "BeforeTool": entry("memory-atoms-pre-tool", "pre-tool", 10000, "write_file|replace"),
        "AfterTool": entry("memory-atoms-post-tool", "post-tool", 10000, "write_file|replace"),
        "SessionEnd": entry("memory-atoms-stop", "stop", 15000, "*"),
    }
    cfg["hooks"] = merge_hooks_dict(cfg.get("hooks"), new_hooks)
    save_json(settings_path, cfg)
    print(f"[gemini] Installed hooks -> {settings_path}")


def install_windsurf():
    hooks_path = os.path.join(home, ".codeium", "windsurf", "hooks.json")
    cfg = load_json(hooks_path, {"hooks": {}})
    new_hooks = {
        "pre_user_prompt": [{"name": "memory-atoms-prompt", "command": [py, agent_py, "windsurf", "prompt"], "timeout": 10000}],
        "pre_write_code": [{"name": "memory-atoms-pre-tool", "command": [py, agent_py, "windsurf", "pre-tool"], "timeout": 10000}],
        "post_write_code": [{"name": "memory-atoms-post-tool", "command": [py, agent_py, "windsurf", "post-tool"], "timeout": 10000}],
        "post_cascade_response": [{"name": "memory-atoms-stop", "command": [py, agent_py, "windsurf", "stop"], "timeout": 15000}],
    }
    cfg["hooks"] = merge_hooks_dict(cfg.get("hooks"), new_hooks)
    save_json(hooks_path, cfg)
    mcp_path = os.path.join(home, ".codeium", "windsurf", "mcp_config.json")
    merge_mcp_file(mcp_path)
    print(f"[windsurf] Installed hooks -> {hooks_path} and MCP server -> {mcp_path}")


def install_antigravity():
    subprocess.run([py, agent_py, "ingest-all", "--agent", "antigravity"], check=False)
    print(f"[antigravity] Scripts updated in {dest}. See config/agents/antigravity.hooks.json if configuring manually.")


def install_claude():
    subprocess.run(["sh", os.path.join(here, "scripts", "install.sh")], check=True)


def print_mcp():
    snippet = {"mcpServers": {"mematoms": {"command": py, "args": [mcp_py]}}}
    print("[mcp] Add this to any MCP-compatible agent (VS Code Copilot, Cline, Roo Code, Zed, OpenCode, Continue, Claude Desktop):")
    print(json.dumps(snippet, indent=2))


handlers = {
    "cursor": install_cursor,
    "codex": install_codex,
    "gemini": install_gemini,
    "windsurf": install_windsurf,
    "antigravity": install_antigravity,
    "claude": install_claude,
    "mcp": print_mcp,
}

if target == "auto":
    found = []
    if os.path.isdir(os.path.join(home, ".cursor")):
        install_cursor(); found.append("cursor")
    if os.path.isdir(os.path.join(home, ".codex")):
        install_codex(); found.append("codex")
    if os.path.isdir(os.path.join(home, ".gemini", "antigravity")):
        install_antigravity(); found.append("antigravity")
    if os.path.isdir(os.path.join(home, ".codeium", "windsurf")):
        install_windsurf(); found.append("windsurf")
    if os.path.isdir(os.path.join(home, ".claude", "projects")):
        install_claude(); found.append("claude")
    if not found:
        print("No agent directory auto-detected; installed scripts and initialized archive.")
        print_mcp()
    else:
        print("Auto-configured for:", ", ".join(found))
elif target == "all":
    for name in ("cursor", "codex", "gemini", "windsurf"):
        handlers[name]()
    print_mcp()
elif target in handlers:
    handlers[target]()
else:
    print(f"Unknown target {target!r}. Use one of: auto, cursor, codex, gemini, windsurf, antigravity, claude, mcp, all", file=sys.stderr)
    sys.exit(1)

print(f"\nWeb view: sh {os.path.join(here, 'scripts', 'start-web.sh')}  ->  http://127.0.0.1:8791")
PYEOF
