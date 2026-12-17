"""B-t06: time budget. settings.json gives UserPromptSubmit 10 s; summarise() waits up to 480 s for `claude -p`.
Runs the real hook as a child process (sandbox env), kills it at 10 s like Claude Code's hook timeout, then inspects what is left."""
import os, shutil, signal, subprocess, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *

real = os.path.join(TDIR, "real_session.jsonl")
shutil.copy(os.path.join(FIX, "real_session.jsonl"), real)


def hook(text, sid, extra_env, limit=10):
    env = dict(os.environ, **extra_env)
    data = json.dumps({"session_id": sid, "transcript_path": real, "cwd": LID, "prompt": text, "hook_event_name": "UserPromptSubmit"})
    t = time.time()
    p = subprocess.Popen([sys.executable, umem.__file__, "prompt"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, env=env, start_new_session=True)
    try:
        out, err = p.communicate(data, timeout=limit)
        return time.time() - t, out, False, p.pid
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGTERM)    # what a hook runner does to the hook process at its timeout
        p.wait(5)
        return time.time() - t, "", True, p.pid


# A. ordinary prompt, no trigger (real session is at 60 % of 1M): archive() + meter only
for i in range(2):
    dt, out, killed, _ = hook("what is the status of the eval job?", "timing-a", {"CLAUDE_STUB": "ok"}, limit=60)
    print(f"A{i + 1}. ordinary prompt on the real 7 MB session: {dt:.2f}s (limit 10 s) context: {json.loads(out)['hookSpecificOutput']['additionalContext'][-25:] if out else None}")

# B. handoff, claude -p answers in 3 s (fast real-world case is ~30-90 s)
for sleep in ("3", "30"):
    a0, r0 = list_auto()
    dt, out, killed, pid = hook("++ evaluate the v4 checkpoint on all test sets", f"timing-b{sleep}", {"CLAUDE_STUB": "slow", "CLAUDE_STUB_SLEEP": sleep})
    time.sleep(0.5)
    a1, r1 = list_auto()
    kids = subprocess.run(["pgrep", "-g", str(pid)], capture_output=True, text=True).stdout.split()  # our own process group only
    left = []
    for k in kids:
        left.append(subprocess.run(["ps", "-o", "pid=,ppid=,command=", "-p", k], capture_output=True, text=True).stdout.strip())
    print(f"B(claude -p takes {sleep:>2} s): hook ran {dt:.1f}s killed_at_10s={killed}; new AUTO_HANDOFF={len(a1) - len(a0)} new raw.xz={len(r1) - len(r0)}; "
          f"output={out.strip()[:80]!r}")
    print("   still running after the hook was killed (orphans):", left or "none")
    if kids:
        os.killpg(pid, signal.SIGKILL)  # clean up only the group this test started
