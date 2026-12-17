"""B-t02: window_for() lookup: prefixes, provider ids, UMEM_WINDOW."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *

for m in ["claude-opus-5-5", "claude-opus-5-5[1m]", "claude-opus-5", "claude-opus-50-preview", "claude-sonnet-5-5",
          "claude-haiku-4-5", "us.anthropic.claude-opus-5-5-v1:0",
          "arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.anthropic.claude-opus-5-5-v1:0",
          "anthropic/claude-opus-5-5", "claude-opus-5-5@20261001", "Claude-Opus-5-5", "<synthetic>", ""]:
    print(f"  {m!r:95} -> {umem.window_for(m)}")
for v in ["500000", "1M", "1e6", "1_000_000", "0", "-5", " 300000 "]:
    os.environ["UMEM_WINDOW"] = v
    try:
        print(f"  UMEM_WINDOW={v!r:12} -> {umem.window_for('claude-opus-5-5')}")
    except Exception as e:
        print(f"  UMEM_WINDOW={v!r:12} -> EXCEPTION {e!r}")
os.environ.pop("UMEM_WINDOW")
# effect of a Bedrock id on the hook: 190k of a real 1M window = 19 %, but the hook thinks 95 %
p = transcript([asst(190000, model="us.anthropic.claude-opus-5-5-v1:0")])
out, j = run_prompt("please also update the README with the new numbers", p)
check("Bedrock model at 19% real usage should not trigger an early handoff", "handoff written" not in out, ctx_line(j))
# UMEM_WINDOW=1M breaks the whole prompt hook (no grounding note at all)
p = transcript([asst(100000)])
out, j = run_prompt("hello there, what is the status of the run", p, env={"UMEM_WINDOW": "1M"})
check("UMEM_WINDOW=1M should not kill the prompt hook", j is not None, repr(out))
# config with a non-number window
import json
cfg = json.load(open(umem.CONF)); bak = json.dumps(cfg)
cfg["context_windows"]["claude-opus-5"] = "1M"; json.dump(cfg, open(umem.CONF, "w"))
out, j = run_prompt("hello there, what is the status of the run", p)
print("  projects.json window '1M' -> hook output:", repr(out[:150]))
open(umem.CONF, "w").write(bak)
