"""The terminal + delayed-kill branch of handoff()/precompact(), fully faked: fake open_terminal, fake claude_pid,
fake subprocess.Popen. Prints what WOULD be killed and when. Then shows the scheduled command has no identity
check by running it against a dummy `sleep` process this test starts itself (stand-in for a reused PID)."""
import sys, os, time, subprocess, sqlite3; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ.update(CLAUDE_STUB="ok", UMEM_NEW_SESSION="1", UMEM_KILL="1")   # in-process only; terminal/kill are faked below
calls = []
umem.open_terminal = lambda root, text: (calls.append(("open_terminal", root, text[:80] + "...")), 0)[1]
real_popen = subprocess.Popen
def FakePopen(argv, **kw):
    if argv[:1] != ["/bin/sh"]:              # claude -p (stub) and ps go to the real Popen
        return real_popen(argv, **kw)
    calls.append(("Popen (NOT run)", argv, sorted(kw)))
umem.subprocess.Popen = FakePopen

for fake_pid in (4242, None):
    fresh(); calls.clear()
    umem.claude_pid = lambda: fake_pid
    d = {"session_id": "kill0001-x", "trigger": "auto", "transcript_path": REAL, "cwd": os.path.join(HOME, "LID")}
    umem.register(d, lid())                      # session is live before the handoff
    _, out = capture(umem.precompact, d, lid())
    ended = sqlite3.connect(umem.DB).execute("SELECT ended FROM live WHERE session_id='kill0001-x'").fetchone()
    print(f"claude_pid() -> {fake_pid}")
    for c in calls: print("   ", c)
    print("    hook stdout:", out.strip()[:60], "...", out.strip()[-150:])
    print("    live.ended set:", ended)
    print("    hook.log:", [l[20:] for l in hooklog().splitlines() if "kill0001" in l and ("terminat" in l or "terminal" in l)])

umem.subprocess.Popen = real_popen
print("\nNo identity check on the scheduled kill: run the exact scheduled command against a process this test owns")
dummy = real_popen(["sleep", "60"])
cmd = ["/bin/sh", "-c", f"sleep 6; kill -TERM {dummy.pid}"]
t0 = time.time(); real_popen(cmd, start_new_session=True).wait()
print(f"  dummy `sleep 60` (pid {dummy.pid}) exit status after {time.time() - t0:.1f} s: {dummy.poll()} (-15 = killed by SIGTERM)")
print("  closed-session case: kill of a pid that no longer exists ->",
      subprocess.run(["/bin/sh", "-c", f"kill -TERM {dummy.pid}"], capture_output=True, text=True).stderr.strip())
fresh()
