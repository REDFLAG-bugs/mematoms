#!/bin/sh
# Real hook entry point (main) with a non-UTF-8 transcript: what does the user see? Run: sh $0
S=/private/tmp/claude-502/-Users-example-LID/00000000-0000-0000-0000-000000000001/scratchpad/umem_sandbox; H=$S/agents/C/home
printf '{"type":"user","message":{"role":"user","content":"hi there"}}\n{"type":"user","message":{"content":[{"type":"tool_result","content":"caf\351"}]}}\n' > $S/agents/C/work/C_tmp/latin1_hook.jsonl
: > $H/.claude/unified_memory/hook.log
python3 $S/harness.py hook C precompact "{\"session_id\":\"hook0001\",\"trigger\":\"auto\",\"cwd\":\"$H/LID\",\"transcript_path\":\"$S/agents/C/work/C_tmp/latin1_hook.jsonl\"}"
echo "exit=$? (stdout above, empty = Claude Code shows nothing)"; echo "hook.log:"; cat $H/.claude/unified_memory/hook.log
