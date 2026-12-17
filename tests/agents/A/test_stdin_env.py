"""stdin edge cases and the off switches (UMEM_OFF, CLAUDE_UMEM_CHILD), plus register()/touch_index() as used at session start.
The harness strips UMEM_OFF / CLAUDE_UMEM_CHILD from hook runs, so the switches are tested in-process (umem.main() with
patched argv / stdin / stdout) inside the sandbox env.
Run: python3 $S/harness.py py A $S/tests/A/test_stdin_env.py"""
import io, json, os, shutil, sqlite3, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _h import *  # noqa: F401,F403
import umem

WORK = os.path.join(os.path.dirname(HOME), "work")   # the harness runs hooks with this cwd


def inproc(event, stdin_text, env=None, cwd=None):
    try:
        here = os.getcwd()
    except OSError:
        here = HOME
    old = (sys.argv, sys.stdin, sys.stdout, dict(os.environ), here)
    sys.argv, sys.stdin, sys.stdout = ["umem.py", event], io.StringIO(stdin_text), io.StringIO()
    os.environ.update(env or {})
    try:
        if cwd:
            os.chdir(cwd)
        umem.main()
        return sys.stdout.getvalue()
    finally:
        out = sys.stdout
        sys.argv, sys.stdin, sys.stdout = old[0], old[1], old[2]
        os.environ.clear(); os.environ.update(old[3])
        try:
            os.chdir(old[4])
        except OSError:
            pass


def live_rows():
    c = sqlite3.connect(umem.DB)
    n = c.execute("SELECT count(*) FROM live").fetchone()[0]
    c.close()
    return n


# --- stdin through the real hook path
for label, raw in (("empty stdin", ""), ("not JSON", "hello"), ('{"cwd": null}', '{"cwd": null}'), ('{"cwd": ""}', '{"cwd": ""}')):
    rc, out, err, ms = hook("session-start", raw, raw=True)
    c = ctx(out) or ""
    head = c.split("\n")[0]
    check(f"{label}: falls back to the hook process cwd and still prints context", c != "" and os.path.realpath(WORK) in head,
          f"rc={rc}, header: {head[:150]!r}")
for label, raw in (("JSON list", "[]"), ('cwd is a number', '{"cwd": 5}')):
    before = log_size()
    rc, out, err, ms = hook("session-start", raw, raw=True)
    check(f"{label}: no output, error logged, exit 0", rc == 0 and out == "" and log_size() > before, f"rc={rc}, hook.log: {log_tail(1)}")

# --- sessions without session_id share one 'unknown' row in the live table
hook("session-start", {"cwd": LID})
hook("session-start", {"cwd": os.path.join(HOME, "play")})
c = sqlite3.connect(umem.DB)
rows = c.execute("SELECT session_id, cwd FROM live WHERE session_id='unknown'").fetchall()
c.close()
check("two sessions without session_id are both registered", len(rows) == 2, f"live rows for 'unknown': {rows}")

# --- off switches
for var in ("UMEM_OFF", "CLAUDE_UMEM_CHILD"):
    n0, l0 = live_rows(), log_size()
    out = inproc("session-start", json.dumps({"session_id": f"off-{var}", "cwd": LID}), env={var: "1"})
    check(f"{var}=1: no output, nothing registered", out == "" and live_rows() == n0, f"stdout={out[:40]!r}, live rows {n0}->{live_rows()}")
for val in ("true", "yes", "1 "):
    out = inproc("session-start", json.dumps({"session_id": "off-x", "cwd": LID}), env={"UMEM_OFF": val})
    check(f"UMEM_OFF={val!r} switches the hook off", out == "", f"hook ran and printed {len(out)} bytes")
out = inproc("session-start", json.dumps({"session_id": "on-ctrl", "cwd": LID}))
check("control: without the switches the in-process call prints context", ctx(out) is not None)

# --- process cwd deleted and no cwd in the payload (os.getcwd() raises)
d = tempfile.mkdtemp(dir=os.path.join(HOME, "play"))
os.chdir(d); os.rmdir(d)
before = log_size()
out = inproc("session-start", "{}")
check("deleted process cwd + no cwd in payload: still prints context", out != "", f"stdout={out!r}; hook.log: {log_tail(1)}")
os.chdir(HOME)

# --- touch_index is not called by session_start: a brand-new project is missing from PROJECTS.md until a session ends
fresh = os.path.join(HOME, "play", "brand_new_project")
os.makedirs(fresh, exist_ok=True)
hook("session-start", {"session_id": "new1", "cwd": fresh})
pj = open(os.path.join(BASE, "PROJECTS.md")).read() if os.path.isfile(os.path.join(BASE, "PROJECTS.md")) else ""
check("session-start adds a new project to PROJECTS.md", fresh in pj, "PROJECTS.md has no line for it after session-start")


# --- touch_index read-modify-write without a lock: parallel writers lose lines
# (30 python processes in the sandbox env, each calling umem.touch_index for its own root at the same moment)
import subprocess, time
pjp = os.path.join(BASE, "PROJECTS.md")
bak = open(pjp).read() if os.path.isfile(pjp) else None
open(pjp, "w").write("")
go = time.time() + 1.5
code = ("import time, umem, sys; i = int(sys.argv[1]); time.sleep(max(0, %r - time.time())); "
        "umem.touch_index({'_root': '/race/p%%02d' %% i, 'name': 'p%%02d' %% i}, 'note')") % go
ps = [subprocess.Popen([sys.executable, "-c", code, str(i)]) for i in range(30)]
[p.wait() for p in ps]
got = [l for l in open(pjp).read().splitlines() if "/race/" in l]
check("30 parallel touch_index calls keep 30 lines", len(got) == 30, f"PROJECTS.md kept {len(got)} of 30 lines")
if bak is None:
    os.remove(pjp)
else:
    open(pjp, "w").write(bak)

done()
