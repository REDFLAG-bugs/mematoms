"""B-t01: context_usage() parsing edge cases."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *

cu = umem.context_usage
print("1. no usage records:", cu(transcript([user("hi"), user("there")])))
print("2. missing file:", cu("/nonexistent/x.jsonl"), "| empty path:", cu(""))
p = transcript([asst(500000), user("x")], raw_tail='{"type":"assistant","message":{"usage":{"input_tok')
print("3. malformed (truncated) last line, older good record 500k:", cu(p))
# 4. last usage record more than 3 MB before the end (a huge tool result follows)
big = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "x" * 3_200_000}]}}
p = transcript([asst(950000), big])
r = cu(p)
check("4. 950k usage followed by a 3.2 MB tool_result line -> meter should still say 950k", r[0] == 950000, f"got {r}  BUG if 0")
# 5. sidechain / subagent record after the main one
p = transcript([asst(900000), asst(12000, side=True)])
r = cu(p)
check("5. main 900k then sidechain 12k -> should report 900k", r[0] == 900000, f"got {r}")
# 6. cache fields missing
p = transcript([asst(0, usage={"input_tokens": 1000, "output_tokens": 5})])
print("6. cache fields missing:", cu(p))
# 7. cache field null (JSON null)
p = transcript([asst(0, usage={"input_tokens": 1000, "cache_read_input_tokens": None, "output_tokens": 5})])
try:
    print("7. cache field null:", cu(p))
except Exception as e:
    print(f"7. cache field null -> EXCEPTION {e!r}")
    out, j = run_prompt("please continue with the work we discussed earlier", p)
    print("   prompt hook output with null field:", repr(out))
# 8. model missing
p = transcript([asst(150000, model=None)])
print("8. model missing:", cu(p), "-> window", umem.window_for(cu(p)[1]))
# 9. synthetic assistant record with zero usage after a real one (Claude Code writes these for API errors / interrupts)
syn = asst(0, model="<synthetic>", usage={"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0,
                                         "cache_read_input_tokens": 0}, text="API Error: Request timed out.")
p = transcript([asst(950000), syn])
r = cu(p)
check("9. 950k then <synthetic> zero-usage record -> should still report 950k", r[0] == 950000, f"got {r}")
out, j = run_prompt("Please refactor the whole decoder and benchmark all checkpoints end to end", p)
print("   hook context line:", ctx_line(j))
# 10. compaction: last assistant usage is the pre-compact 950k, then a compact boundary + summary
comp = [asst(950000), {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted",
                       "compactMetadata": {"trigger": "manual", "preTokens": 950000}},
        user("This session is being continued from a previous conversation that ran out of context. Summary: ...")]
p = transcript(comp)
r = cu(p)
check("10. right after /compact the meter should not still say 950k", r[0] < 200000, f"got {r}")
out, j = run_prompt("now continue with the next step of the eval please", p, env={"CLAUDE_STUB": "ok"})
check("10b. first prompt after /compact should NOT trigger an early handoff", "handoff written" not in out, ctx_line(j) or out[:200])
# 11. real fixture
t = time.time()
print("11. real 7 MB fixture:", cu(os.path.join(FIX, "real_session.jsonl")), f"{time.time() - t:.3f}s")
