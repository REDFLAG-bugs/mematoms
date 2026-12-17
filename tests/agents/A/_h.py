"""Shared helpers for agent A tests. Run every test as:  python3 $S/harness.py py A $S/tests/A/<test>.py
Hooks are invoked through `harness.py hook A ...` (a subprocess), so each case is a real end-to-end hook run in the sandbox."""
import contextlib, json, os, pwd, shutil, subprocess, sys, time

TESTS = os.path.dirname(os.path.abspath(__file__))
S = os.path.dirname(os.path.dirname(TESTS))
HARNESS = os.path.join(S, "harness.py")
HOME = os.environ["HOME"]
assert HOME.startswith(os.path.join(S, "agents", "A")), "run through: harness.py py A <file>"
BASE = os.path.join(HOME, ".claude", "unified_memory")
CONF = os.path.join(BASE, "projects.json")
LID = os.path.join(HOME, "LID")
PLAY = os.path.join(HOME, "play")          # scratch dirs for cwd cases
HOOKLOG = os.path.join(BASE, "hook.log")
RESULTS = []


def hook(event, data, extra_env=None, raw=False):
    """Run one hook via the harness. Returns (rc, stdout, stderr, ms)."""
    payload = data if raw else json.dumps(data)
    # the harness derives the REAL home from $HOME to guard it; give it the real one (it then forces HOME=sandbox for the hook)
    env = dict(os.environ, HOME=pwd.getpwuid(os.getuid()).pw_dir, **(extra_env or {}))
    t = time.perf_counter()
    p = subprocess.run([sys.executable, HARNESS, "hook", "A", event, "-"], input=payload, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout, p.stderr, (time.perf_counter() - t) * 1000


def ctx(stdout):
    """additionalContext of a session-start output, or None if there was no (valid) output."""
    try:
        return json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    except Exception:  # noqa: BLE001
        return None


def log_tail(n=3):
    try:
        return open(HOOKLOG).read().splitlines()[-n:]
    except OSError:
        return []


def log_size():
    try:
        return len(open(HOOKLOG).read().splitlines())
    except OSError:
        return 0


@contextlib.contextmanager
def conf_text(text):
    """Temporarily replace projects.json with `text` (None = delete it)."""
    bak = open(CONF).read()
    try:
        if text is None:
            os.remove(CONF)
        else:
            open(CONF, "w").write(text)
        yield
    finally:
        open(CONF, "w").write(bak)


def conf_with(**over):
    c = json.load(open(CONF))
    c.update(over)
    return json.dumps(c)


def mkdir(*parts):
    p = os.path.join(PLAY, *parts)
    os.makedirs(p, exist_ok=True)
    return p


def check(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(f"[{'PASS' if ok else 'BUG '}] {name}" + (f"\n        {detail}" if detail else ""))


def done():
    bugs = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS)} checks, {len(bugs)} show a bug" + (": " + "; ".join(bugs) if bugs else ""))
