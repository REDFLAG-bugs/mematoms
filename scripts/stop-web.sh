#!/bin/sh
# Stop the web view: only the PID in the PID file, and only if that process is umem_web.py (a reused PID is left alone).
PIDF="$HOME/.claude/unified_memory/web.pid"
[ -f "$PIDF" ] || exit 0
PID="$(cat "$PIDF")"
case "$PID" in ''|*[!0-9]*) rm -f "$PIDF"; exit 0;; esac
if ps -o command= -p "$PID" 2>/dev/null | grep -q "umem/umem_web.py"; then kill "$PID" && echo "stopped web view pid $PID"; fi
rm -f "$PIDF"
