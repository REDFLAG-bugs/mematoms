"""G4: early handoff inside UserPromptSubmit (timeout 10 s in settings.json) vs `claude -p` (timeout 480 s in umem.py).
Simulates Claude Code killing the hook at 10 s (SIGKILL to the hook process only; whether Claude Code kills the whole process
group is NOT verified). Uses the slow `claude` stub (sleeps 40 s). Checks: was the prompt blocked? was a handoff .md written?
is the `claude -p` child left running (orphan)? Then repeats once more to show every later prompt starts another child."""
import glob, os, subprocess, time
from common import run, hook_input, LID, WORK, SANDBOX

auto_dir = os.path.join(LID, "codemix", "docs", "handoffs_auto")


def stub_children():
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
    return [l.strip() for l in out.splitlines() if os.path.join(SANDBOX, "bin", "claude") in l and "-p" in l]


before = set(glob.glob(os.path.join(auto_dir, "AUTO_HANDOFF_*.md")))
for attempt in (1, 2):
    r = run("prompt", hook_input("UserPromptSubmit", sid=f"g-timeout-{attempt}", prompt="++ please retrain the whole model end to end"),
            env={"CLAUDE_STUB": "slow", "CLAUDE_STUB_SLEEP": "40"}, timeout=10)
    print(f"attempt {attempt}: hook ran {r['ms']:.0f} ms, killed at timeout={r['timed_out']}, rc={r['rc']}, stdout={r['out'][:120]!r}")
    blocked = '"decision": "block"' in r["out"]
    print(f"   prompt blocked? {blocked}  grounding sent? {'Grounding' in r['out']}")
    time.sleep(1)
    kids = stub_children()
    print(f"   `claude -p` stub processes still running after the hook died: {len(kids)}")
    for k in kids:
        print("     ", k[:160])
after = set(glob.glob(os.path.join(auto_dir, "AUTO_HANDOFF_*.md")))
raws = glob.glob(os.path.join(auto_dir, "raw", "*g-timeo*"))
print(f"new AUTO_HANDOFF_*.md files: {len(after - before)}; raw conversation dumps written: {len(raws)}")

# For comparison: same request with a fast stub and no timeout pressure
r = run("prompt", hook_input("UserPromptSubmit", sid="g-timeout-fast", prompt="++ please retrain the whole model end to end"),
        env={"CLAUDE_STUB": "ok"}, timeout=60)
print(f"fast stub: {r['ms']:.0f} ms rc={r['rc']} stdout={r['out'][:200]!r}")

# clean up our orphaned stub children (sandbox processes only)
for k in stub_children():
    pid = int(k.split()[0])
    os.kill(pid, 15)
    print("cleaned up orphan stub pid", pid)
