#!/bin/sh
# Remove the memory-atoms hooks. Data stays unless you pass --purge.
set -e
SETTINGS="$HOME/.claude/settings.json"
cp "$SETTINGS" "$SETTINGS.bak_memory_atoms_uninstall_$(date +%Y%m%d%H%M%S)"
jq '.hooks = ((.hooks // {}) | with_entries(.value |= map(select([.hooks[]?.command] | map(test("umem/umem.py")) | any | not))) | with_entries(select(.value | length > 0)))' \
  "$SETTINGS" > "$SETTINGS.new" && mv "$SETTINGS.new" "$SETTINGS"
sh "$(dirname "$0")/stop-web.sh"
if [ "$1" = "--purge" ]; then rm -rf "$HOME/.claude/hooks/umem" "$HOME/.claude/unified_memory"; echo "Hooks removed and data deleted."; else echo "Hooks removed. Data kept in ~/.claude/unified_memory (delete it with --purge)."; fi
