#!/bin/sh
# Start the web view on http://127.0.0.1:8791 (localhost only). Stops an older copy first, by its PID file only (no pkill -f).
PORT="${1:-8791}"
PIDF="$HOME/.claude/unified_memory/web.pid"
sh "$(dirname "$0")/stop-web.sh"
nohup /usr/bin/python3 "$HOME/.claude/hooks/umem/umem_web.py" --port "$PORT" > "$HOME/.claude/unified_memory/web.log" 2>&1 &
echo $! > "$PIDF"
sleep 1
if kill -0 "$(cat "$PIDF")" 2>/dev/null; then echo "Web view: http://127.0.0.1:$PORT (pid $(cat "$PIDF"))"; else echo "Web view did not start; see ~/.claude/unified_memory/web.log"; fi
