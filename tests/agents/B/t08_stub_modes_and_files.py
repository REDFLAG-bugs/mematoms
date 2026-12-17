"""B-t08: stub claude ok / fail / empty on the real 7 MB session; what the handoff contains; files left on disk per handoff."""
import os, shutil, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *

real = os.path.join(TDIR, "real_session.jsonl")
shutil.copy(os.path.join(FIX, "real_session.jsonl"), real)
log = os.path.join(SB, "stub_calls.log")
REQ = 'Evaluate v4 on "all" test sets — Tamil: எல்லா test set; then commit'
for mode in ("ok", "fail", "empty"):
    a0, r0 = list_auto()
    t = time.time()
    out, j = run_prompt("++ " + REQ, real, sid=f"stub{mode}-0000", env={"CLAUDE_STUB": mode})
    dt = time.time() - t
    a1, r1 = list_auto()
    new = sorted(set(a1) - set(a0)); rawn = sorted(set(r1) - set(r0))
    body = open(os.path.join(auto_dir(), new[-1]), encoding="utf-8").read() if new else ""
    print(f"[{mode}] {dt:.2f}s  handoff={new[-1] if new else None}  size={len(body)}  raw={rawn[-1] if rawn else None} "
          f"({os.path.getsize(os.path.join(auto_dir(), 'raw', rawn[-1])) if rawn else 0} bytes)")
    print("    method:", body.split("Reason: ")[1].split(")")[1][:40] if body else None, "| carries request:", REQ in body,
          "| note:", (j or {}).get("hookSpecificOutput", {}).get("additionalContext", "").split("\n")[1][:70])
    time.sleep(1.1)
print("hook.log claude -p lines:", [l[-90:] for l in open(os.path.join(umem.BASE, "hook.log")).read().splitlines() if "claude -p rc" in l][-2:])
# the summary prompt claude -p receives for a '++' handoff at 60 % still says the window 'just filled'
captured = {}
real_run = umem.subprocess.run
umem.subprocess.run = lambda argv, **k: captured.setdefault("input", k.get("input")) and (_ for _ in ()).throw(OSError("captured"))
umem.summarise("[2026-10-29T01:00] USER: hi", umem.project(LID), "x", request=REQ)
umem.subprocess.run = real_run
print("summary prompt head:", captured["input"][:150].replace("\n", " "))
print("request item:", [l for l in captured["input"].splitlines() if l.startswith("9.")][0][:140])
# disk footprint
d = auto_dir()
tot = sum(os.path.getsize(os.path.join(d, "raw", f)) for f in os.listdir(os.path.join(d, "raw")))
print(f"handoffs_auto now holds {len([f for f in os.listdir(d) if f.startswith('AUTO')])} AUTO_HANDOFF files, "
      f"{len(os.listdir(os.path.join(d, 'raw')))} raw .xz ({tot / 1e6:.2f} MB), INDEX.md {len(open(os.path.join(d, 'INDEX.md')).read().splitlines())} lines")
