"""B-t05: no terminal window (VS Code, ssh, tmux, Ghostty, Warp... = TERM_PROGRAM not Apple_Terminal/iTerm) -> a full handoff on EVERY prompt."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
os.environ["CLAUDE_STUB"] = "ok"
os.environ["UMEM_NEW_SESSION"] = "1"          # as on a real machine
os.environ["TERM_PROGRAM"] = "vscode"         # a terminal open_terminal() does not know -> returns None, nothing spawned
log = os.path.join(SB, "stub_calls.log")
n0 = len(open(log).read().splitlines())
a0, r0 = list_auto()
p = transcript([asst(920000)])
sid = "repeat0000-" + str(int(time.time()))
for i, text in enumerate(["what is the WER of the last run now?", "ok and the RTF on GPU 0 for that?", "thanks, now commit it please"]):
    t = time.time()
    out, j = run_prompt(text, p, sid=sid)
    print(f"prompt {i + 1}: {time.time() - t:5.2f}s  handoff={'handoff written' in out}")
    time.sleep(1.1)  # real prompts are seconds apart; avoids the same-second name clash (tested separately below)
a1, r1 = list_auto()
n1 = len(open(log).read().splitlines())
check("3 prompts in one session at 92% should give at most 1 handoff", len(a1) - len(a0) <= 1,
      f"{len(a1) - len(a0)} new AUTO_HANDOFF files, {len(r1) - len(r0)} new raw .xz, {n1 - n0} claude -p calls")
idx = open(os.path.join(auto_dir(), "INDEX.md")).read().splitlines()
print("INDEX.md tail:\n  " + "\n  ".join(idx[-3:]))
# same-second clash: two handoffs of one session inside one second share a file name -> the first is overwritten
a2, r2 = list_auto()
out1, _ = run_prompt("++ first request: evaluate checkpoint A", p, sid=sid)
out2, _ = run_prompt("++ second request: evaluate checkpoint B", p, sid=sid)
a3, r3 = list_auto()
lines = [l for l in open(os.path.join(SB, "home", ".claude", "unified_memory", "hook.log")).read().splitlines() if "handoff /" in l][-2:]
check("two handoffs in one second should give two files", len(a3) - len(a2) == 2, f"{len(a3) - len(a2)} new file(s); hook.log: " + " || ".join(l[-75:] for l in lines))
body = open(os.path.join(auto_dir(), sorted(set(a3) - set(a2))[-1])).read()
print("  surviving file carries:", [l for l in body.splitlines() if "Request carried" in l])
del os.environ["TERM_PROGRAM"]
