#!/bin/sh
# E2E through the real hook entry point (harness.py hook). Two sessions in the sandbox LID project; session 2's prompt
# context should list session 1, and session 2's pre-tool should warn about the file session 1 edited.
# Note: claude_pid() walks up from the hook process; under the harness it finds whatever claude runs the test (if any).
S=$(cd "$(dirname "$0")/../.." && pwd)
H="python3 $S/harness.py"
L=$S/agents/E/home/LID
T=$S/agents/E/home/E_transcripts/e2e.jsonl; mkdir -p "$(dirname "$T")"; echo '{"type":"user","message":{"content":"hi"}}' > "$T"
$H hook E session-start "{\"session_id\":\"e2e11111-s1\",\"cwd\":\"$L\"}" > /dev/null
$H hook E prompt "{\"session_id\":\"e2e11111-s1\",\"cwd\":\"$L\",\"prompt\":\"e2e: tune the beam\",\"transcript_path\":\"$T\"}" > /dev/null
$H hook E post-tool "{\"session_id\":\"e2e11111-s1\",\"cwd\":\"$L\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$L/beam.py\"}}"
echo "--- session 2 prompt context (other-sessions part):"
$H hook E prompt "{\"session_id\":\"e2e22222-s2\",\"cwd\":\"$L\",\"prompt\":\"hello\",\"transcript_path\":\"$T\"}" | python3 -c "import json,sys; c=json.load(sys.stdin)['hookSpecificOutput']['additionalContext']; print(c[c.find('Other live'):][:400] if 'Other live' in c else 'NO other-sessions block')"
echo "--- session 2 pre-tool on beam.py:"
$H hook E pre-tool "{\"session_id\":\"e2e22222-s2\",\"cwd\":\"$L\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$L/beam.py\"}}"
echo; echo "--- pid stored for session 1 and what it is:"
P=$(sqlite3 "$S/agents/E/home/.claude/unified_memory/conversations.db" "SELECT pid FROM live WHERE session_id='e2e11111-s1'")
echo "pid=$P  $(ps -o command= -p "$P" 2>/dev/null)"
