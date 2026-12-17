"""G7: why the grounding text appeared twice. Part A reads the fixture copy of the live transcript (read-only) and lists every
UserPromptSubmit hook attachment with the user prompt and queue operations around it. Part B reproduces it in the sandbox:
two prompts with no assistant reply in between give byte-identical grounding blocks (same context meter)."""
import json, os
from common import run, hook_input, FIXTURE

LIVE = "/Users/example/.claude/projects/-Users-example-LID/00000000-0000-0000-0000-000000000001.jsonl"
src = LIVE if os.path.exists(LIVE) else FIXTURE  # read-only
lines = open(src, encoding="utf-8").read().splitlines()
print(f"A. {src} ({len(lines)} records)")
for i, l in enumerate(lines):
    r = json.loads(l)
    if r.get("type") == "queue-operation":
        print(f"  #{i + 1} {r['timestamp'][11:19]} queue {r['operation']:8s} {str(r.get('content', ''))[:60]!r}")
    a = r.get("attachment") or {}
    if a.get("type") == "hook_additional_context" and a.get("hookEvent") == "UserPromptSubmit":
        parent = next((json.loads(x) for x in lines[max(0, i - 15):i] if json.loads(x).get("uuid") == r.get("parentUuid")), {})
        txt = (parent.get("message") or {}).get("content")
        print(f"  #{i + 1} {r['timestamp'][11:19]} hook context ({len(a['content'])} block): {a['content'][0][:40]!r} ... "
              f"{a['content'][0].split('Context ')[-1][:26]!r}  <- prompt {str(txt)[:50]!r}")
blobs = [l for l in lines if '"api-request-blob"' in l[:40] and l.count("Grounding (LID") >= 2]
print(f"  API request blobs containing 2+ grounding blocks: {len(blobs)}")

print("\nB. sandbox: two prompts, no assistant turn between (= a prompt typed while Claude is still working, i.e. queued)")
d1 = run("prompt", hook_input("UserPromptSubmit", sid="g-dup", prompt="create proper document"), env={"UMEM_EARLY_HANDOFF": "0"})
d2 = run("prompt", hook_input("UserPromptSubmit", sid="g-dup", prompt="ask questions where needed."), env={"UMEM_EARLY_HANDOFF": "0"})
g1 = json.loads(d1["out"])["hookSpecificOutput"]["additionalContext"].split("\n")[0]
g2 = json.loads(d2["out"])["hookSpecificOutput"]["additionalContext"].split("\n")[0]
print("  first grounding line identical:", g1 == g2)
print("  ", g1[-60:])
