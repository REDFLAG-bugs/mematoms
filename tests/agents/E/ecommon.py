"""Shared helpers for agent E tests (live-session registry). Run tests only via: python3 harness.py py E <test>.py"""
import contextlib, datetime, io, json, os, shutil, subprocess, sys
import umem

SANDBOX_HOME = umem.HOME
assert "umem_sandbox" in SANDBOX_HOME, "not running inside the harness sandbox"
_sleepers = []


def fresh(name):
    """Point umem at an empty store for this test (inside the sandbox HOME)."""
    base = os.path.join(SANDBOX_HOME, ".claude", "umem_E_tests", name)
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base)
    umem.BASE = base
    umem.DB = os.path.join(base, "conversations.db")
    return base


def proj_dir(name):
    d = os.path.join(SANDBOX_HOME, "E_projects", name)
    os.makedirs(d, exist_ok=True)
    return d


def transcript(name, prompts=("hello",)):
    p = os.path.join(SANDBOX_HOME, "E_transcripts", name + ".jsonl")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        for t in prompts:
            fh.write(json.dumps({"type": "user", "timestamp": "2026-10-29T10:00:00", "message": {"role": "user", "content": t}}) + "\n")
    return p


def sleeper():
    """A harmless process we own; its PID plays a 'claude' PID."""
    p = subprocess.Popen(["sleep", "300"])
    _sleepers.append(p)
    return p.pid


def kill(pid):
    for p in _sleepers:
        if p.pid == pid:
            p.kill()
            p.wait()


def cleanup():
    for p in _sleepers:
        if p.poll() is None:
            p.kill()
            p.wait()


def set_pid(pid):
    umem.claude_pid = lambda: pid


def run_hook(fn, data, proj):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(data, proj)
    return buf.getvalue()


def prompt(sid, cwd, text, pid):
    set_pid(pid)
    return run_hook(umem.prompt, dict(session_id=sid, cwd=cwd, prompt=text, transcript_path=transcript(sid)), umem.project(cwd))


def ctx(out):
    """additionalContext of a hook's JSON output ('' if none)."""
    if not out.strip():
        return ""
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


def tool(sid, cwd, phase, path, key="file_path", tool_name="Edit"):
    d = dict(session_id=sid, cwd=cwd, tool_name=tool_name, tool_input={key: path})
    return run_hook(lambda a, b: umem.tool(a, b, phase), d, umem.project(cwd))


def q(sql, *args):
    c = umem.db()
    r = c.execute(sql, args).fetchall()
    c.close()
    return r


def ago(**kw):
    return (datetime.datetime.now() - datetime.timedelta(**kw)).strftime("%F %T")


def show(label, value):
    print(f"{label}: {value}")
