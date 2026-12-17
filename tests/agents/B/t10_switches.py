"""B-t10: env switches around the early handoff."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
os.environ["CLAUDE_STUB"] = "empty"
p = transcript([asst(950000)])
a0, _ = list_auto()
out, j = run_prompt("please benchmark all the checkpoints end to end", p, env={"UMEM_EARLY_HANDOFF": "0"})
a1, _ = list_auto()
check("UMEM_EARLY_HANDOFF=0 -> no handoff, meter still shown", len(a1) == len(a0) and j is not None, ctx_line(j))
time.sleep(1.1)
out, j = run_prompt("please benchmark all the checkpoints end to end", p, env={"UMEM_PROMPT_GUARD": "0"})
a2, _ = list_auto()
check("UMEM_PROMPT_GUARD=0 + trigger -> a handoff is written; is the user/session told?", bool(out), f"{len(a2) - len(a1)} handoff written, hook stdout={out!r}")
out, j = run_prompt("++ go", p, env={"UMEM_EARLY_HANDOFF": "0"})
print("'++ go' with UMEM_EARLY_HANDOFF=0 -> prompt passed on as-is ('++' not stripped for Claude):", ctx_line(j))
