#!/bin/sh
# Install memory-atoms for every Claude Code session of this user. Safe to run again.
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
DEST="$HOME/.claude/hooks/umem"; STORE="$HOME/.claude/unified_memory"; SETTINGS="$HOME/.claude/settings.json"
command -v jq >/dev/null || { echo "jq is needed (macOS has it at /usr/bin/jq)"; exit 1; }
mkdir -p "$DEST" "$STORE"
cp "$HERE/src/umem.py" "$HERE/src/umem_agent.py" "$HERE/src/umem_mcp.py" "$HERE/src/umem_web.py" "$HERE/src/umem_web.html" "$HERE/src/d3.v7.9.0.min.js" "$DEST/"
mkdir -p "$HOME/.claude/agents" "$HOME/.claude/skills/ask"   # /ask side-bar: Haiku subagent inside the session
cp "$HERE/config/claude/agents/archive-answerer.md" "$HOME/.claude/agents/"
cp "$HERE/config/claude/skills/ask/SKILL.md" "$HOME/.claude/skills/ask/"
[ -f "$STORE/projects.json" ] || cp "$HERE/config/projects.example.json" "$STORE/projects.json"
[ -f "$SETTINGS" ] || echo '{}' > "$SETTINGS"
cp "$SETTINGS" "$SETTINGS.bak_memory_atoms_$(date +%Y%m%d%H%M%S)"
# remove any earlier umem.py hooks, then add the current set (no duplicates)
jq --slurpfile add "$HERE/config/settings.hooks.json" '
  .hooks = ((.hooks // {}) | with_entries(.value |= map(select([.hooks[]?.command] | map(test("umem/umem.py")) | any | not))))
  | reduce ($add[0].hooks | to_entries[]) as $e (.; .hooks[$e.key] = ((.hooks[$e.key] // []) + $e.value))
  | .hooks |= with_entries(select(.value | length > 0))' "$SETTINGS" > "$SETTINGS.new" && mv "$SETTINGS.new" "$SETTINGS"
[ -f "$HOME/.claude/CLAUDE.md" ] || cp "$HERE/config/CLAUDE.global.example.md" "$HOME/.claude/CLAUDE.md"
/usr/bin/python3 "$DEST/umem.py" ingest-all | tail -1
echo "Installed. Hooks are active in new sessions. Web view: sh $HERE/scripts/start-web.sh"
