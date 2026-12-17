#!/bin/sh
# Full-length run: stub claude sleeps 600 s; summarise() must give up at 480 s and write the fallback.
# Measures total hook wall time vs the 600 s PreCompact timeout. Takes ~8 min. Run: sh $0
S=/private/tmp/claude-502/-Users-example-LID/00000000-0000-0000-0000-000000000001/scratchpad/umem_sandbox; H=$S/agents/C/home
mkdir -p $H/slowproj; rm -rf $H/.claude/unified_memory/projects/*slowproj*
start=$(date +%s)
CLAUDE_STUB=slow CLAUDE_STUB_SLEEP=600 python3 $S/harness.py hook C precompact "{\"session_id\":\"slow0480\",\"trigger\":\"auto\",\"cwd\":\"$H/slowproj\",\"transcript_path\":\"$S/fixtures/real_session.jsonl\"}"
end=$(date +%s)
echo "hook wall time: $((end-start)) s (PreCompact timeout in settings: 600 s)"
D=$(echo $H/.claude/unified_memory/projects/*slowproj*/handoffs); ls -la $D $D/raw
grep slow0480 $H/.claude/unified_memory/hook.log
head -12 $D/AUTO_HANDOFF_*slow0480.md
