"""Shared helpers for agent G tests. Run only through `harness.py py G <file>` (HOME = sandbox)."""
import json, os, subprocess, sys, time

HOME = os.environ["HOME"]
SANDBOX = os.environ["UMEM_SANDBOX"]
assert "/umem_sandbox/agents/G" in HOME, "not running inside sandbox G"
UMEM = os.path.join(HOME, ".claude", "hooks", "umem", "umem.py")
BASE = os.path.join(HOME, ".claude", "unified_memory")
FIXTURE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fixtures", "real_session.jsonl")
LID = os.path.join(HOME, "LID")
WORK = os.path.join(SANDBOX, "work")


def run(event, data, env=None, timeout=60, raw=None, argv_extra=()):
    """Run umem.py <event> like Claude Code does (JSON on stdin). Returns dict(rc, out, err, ms, timed_out)."""
    e = dict(os.environ)
    e.update(env or {})
    stdin = raw if raw is not None else json.dumps(data)
    t = time.time()
    p = subprocess.Popen([sys.executable, UMEM, event, *argv_extra], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, env=e, cwd=WORK)
    try:
        out, err = p.communicate(stdin, timeout=timeout)
        to = False
    except subprocess.TimeoutExpired:
        p.kill()  # what Claude Code does when a hook passes its timeout (approximation)
        out, err = p.communicate()
        to = True
    return dict(rc=p.returncode, out=out, err=err, ms=(time.time() - t) * 1000, timed_out=to)


def hook_input(event_name, sid="g-test-session-0001", transcript=FIXTURE, cwd=None, **kw):
    d = {"session_id": sid, "transcript_path": transcript, "cwd": cwd or LID, "hook_event_name": event_name}
    d.update(kw)
    return d


def show(label, r, n=300):
    print(f"[{label}] rc={r['rc']} ms={r['ms']:.0f} timed_out={r['timed_out']} stdout={r['out'][:n]!r} stderr={r['err'][-n:]!r}")
