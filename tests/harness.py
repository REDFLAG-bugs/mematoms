#!/usr/bin/env python3
"""Test harness for the unified-memory hooks (umem.py, umem_web.py). Every test must go through it.

  harness.py setup <agent>                     make/refresh sandbox <agent>: own HOME, scripts, config, stubs on PATH
  harness.py check <agent>                     verify the sandbox settings (isolation, stubs, guards) — exits 1 on any problem
  harness.py hook  <agent> <event> <json|@file|->   run one hook event (session-start, prompt, precompact, session-end, pre-tool, post-tool)
  harness.py cli   <agent> <args...>           run umem.py CLI (search, show, sessions, stats, ingest-all)
  harness.py py    <agent> <python-file>       run a python test file with the sandbox env (import umem works; HOME = sandbox)
  harness.py web   <agent> <port>              start umem_web.py for the sandbox on 127.0.0.1:<port> (prints pid)
  harness.py env   <agent>                     print the env the sandbox uses
  harness.py guard snapshot | verify           fingerprint the REAL files; verify exits 1 if anything changed
Env passed through to hooks: CLAUDE_STUB=ok|fail|slow|empty, CLAUDE_STUB_SLEEP, UMEM_* (except the forced ones below).
Forced in every run: HOME=<sandbox>/home, UMEM_NEW_SESSION=0, UMEM_KILL=0, TERM_PROGRAM unset, CLAUDE_CONFIG_DIR=<sandbox>/home/.claude,
PATH starts with the stub dir (claude, osascript). Stub calls are logged to <sandbox>/stub_calls.log."""
import glob, hashlib, json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REAL_HOME = os.path.expanduser("~")
SANDBOXES = os.environ.get("UMEM_SANDBOXES") or os.path.join(HERE, "agents_sandbox" if os.path.basename(HERE) == "tests" else "agents")
GUARD = os.path.join(HERE, "guard.json")
FORCED = {"UMEM_NEW_SESSION": "0", "UMEM_KILL": "0"}

STUB_CLAUDE = """#!/bin/sh
echo "$(date '+%F %T') claude $*" >> "$UMEM_SANDBOX/stub_calls.log"
case "${CLAUDE_STUB:-ok}" in
  fail) cat > /dev/null; echo "stub failure" >&2; exit 1;;
  slow) cat > /dev/null; sleep "${CLAUDE_STUB_SLEEP:-600}"; exit 0;;
  empty) cat > /dev/null; exit 0;;
  ask) cat > /dev/null; printf '%s' '{"is_error":false,"total_cost_usd":0.001,"modelUsage":{"claude-haiku-5-5":{}},"result":"{\\"answer\\": \\"Training ran on GPU 1 [S1].\\", \\"cites\\": [{\\"id\\": \\"S1\\", \\"quote\\": \\"GPU 1 only rule kept\\"}, {\\"id\\": \\"S1\\", \\"quote\\": \\"a sentence that is in no source at all\\"}, {\\"id\\": \\"S99\\", \\"quote\\": \\"x y z w\\"}]}"}';;
  askbad) cat > /dev/null; echo "not json at all";;
  *) cat > /dev/null; echo "# Stub handoff"; for i in $(seq 1 40); do echo "- stub line $i: 0.379 WER, /tmp/x"; done;;
esac
"""
STUB_OSA = """#!/bin/sh
echo "$(date '+%F %T') osascript $*" >> "$UMEM_SANDBOX/stub_calls.log"
exit 0
"""


def box(agent):
    return os.path.join(SANDBOXES, agent)


def env(agent):
    b = box(agent)
    e = {k: v for k, v in os.environ.items() if k not in ("TERM_PROGRAM", "UMEM_OFF", "CLAUDE_UMEM_CHILD", "CLAUDE_CONFIG_DIR")}
    e.update(FORCED)
    e.update(HOME=os.path.join(b, "home"), CLAUDE_CONFIG_DIR=os.path.join(b, "home", ".claude"), UMEM_SANDBOX=b,
             PATH=os.path.join(b, "bin") + os.pathsep + "/usr/bin:/bin:/usr/sbin:/sbin", PYTHONPATH=os.path.join(b, "home", ".claude", "hooks", "umem"),
             PYTHONDONTWRITEBYTECODE="1")
    return e


def script(agent, name):
    return os.path.join(box(agent), "home", ".claude", "hooks", "umem", name)


def setup(agent):
    b = box(agent)
    h = os.path.join(b, "home")
    for d in ("bin", "work", "home/.claude/hooks/umem", "home/.claude/unified_memory", "home/.claude/projects"):
        os.makedirs(os.path.join(b, d), exist_ok=True)
    src = os.environ.get("UMEM_SRC") or (os.path.join(HERE, "src") if os.path.isdir(os.path.join(HERE, "src")) else os.path.join(HERE, "..", "src"))
    for f in os.listdir(src):
        if f.endswith((".py", ".html", ".js")):
            shutil.copy(os.path.join(src, f), script(agent, f))
    fx = os.environ.get("UMEM_FIXTURES") or os.path.join(HERE, "fixtures")
    conf = json.load(open(os.path.join(fx, "projects.json")))
    for p in conf.get("projects", []):  # point registered roots into the sandbox
        p["root"] = os.path.join(h, "LID")
    json.dump(conf, open(os.path.join(h, ".claude", "unified_memory", "projects.json"), "w"), indent=2)
    os.makedirs(os.path.join(h, "LID", "codemix", "docs"), exist_ok=True)
    open(os.path.join(h, "LID", "codemix", "docs", "HANDOFF_2026-10-29.md"), "w").write("# Handoff fixture\n\n## 1. State\n- fixture\n")
    open(os.path.join(h, "LID", "codemix", "docs", "decisions.md"), "w").write("# Decisions\n\n### D1. Fixture (test)\n- x\n")
    for name, body in (("claude", STUB_CLAUDE), ("osascript", STUB_OSA)):
        p = os.path.join(b, "bin", name)
        open(p, "w").write(body)
        os.chmod(p, 0o755)
    open(os.path.join(b, "stub_calls.log"), "a").close()
    print(f"sandbox ready: {b}\n  HOME={h}\n  fixtures: {os.path.join(HERE, 'fixtures')}")


def check(agent):
    """Verify the sandbox settings. Returns a list of problems (empty = OK)."""
    b, e, probs = box(agent), env(agent), []
    if not os.path.isdir(b):
        return [f"sandbox {agent} missing: run setup"]
    h = e["HOME"]
    if os.path.realpath(h).startswith(os.path.realpath(os.path.join(REAL_HOME, ".claude"))) or os.path.realpath(h) == REAL_HOME:
        probs.append("sandbox HOME points into the real home")
    for k, v in FORCED.items():
        if e.get(k) != v:
            probs.append(f"{k} not forced to {v}")
    if "TERM_PROGRAM" in e:
        probs.append("TERM_PROGRAM still set (would allow opening real terminal windows)")
    for name in ("claude", "osascript"):
        w = subprocess.run(["/usr/bin/which", name], capture_output=True, text=True, env=e).stdout.strip()
        if os.path.realpath(w) != os.path.realpath(os.path.join(b, "bin", name)):
            probs.append(f"`{name}` resolves to {w or 'nothing'}, not the stub")
    probe = ("import os, umem; print(umem.HOME); print(umem.BASE); print(umem.DB); print(os.path.realpath(umem.__file__))")
    out = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); " % os.path.dirname(script(agent, "umem.py")) + probe],
                         capture_output=True, text=True, env=e).stdout.split()
    if len(out) != 4:
        probs.append(f"umem import failed in sandbox: {out}")
    else:
        for v in out:
            if not os.path.realpath(v).startswith(os.path.realpath(b)):
                probs.append(f"umem path outside sandbox: {v}")
    for f in ("umem.py", "umem_web.py", "umem_web.html"):
        if not os.path.isfile(script(agent, f)):
            probs.append(f"missing {f}")
    if not os.path.isfile(os.path.join(h, ".claude", "unified_memory", "projects.json")):
        probs.append("missing sandbox projects.json")
    if os.path.exists(os.path.join(h, ".claude", "settings.json")):
        probs.append("sandbox has a settings.json (tests must call hooks via the harness, not via a Claude settings file)")
    return probs


def run(agent, argv, stdin=None, timeout=900):
    probs = check(agent)
    if probs:
        sys.exit("harness check failed:\n- " + "\n- ".join(probs))
    p = subprocess.run(argv, input=stdin, capture_output=True, text=True, env=env(agent), cwd=os.path.join(box(agent), "work"), timeout=timeout)
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    return p.returncode


def fingerprint():
    """Real files the tests must never change."""
    out = {}
    paths = [os.path.join(REAL_HOME, ".claude", "settings.json"), os.path.join(REAL_HOME, ".claude", "CLAUDE.md"),
             os.path.join(REAL_HOME, ".claude", "unified_memory", "projects.json"),
             os.path.join(REAL_HOME, ".claude", "unified_memory", "PROJECTS.md")]
    paths += glob.glob(os.path.join(REAL_HOME, ".claude", "hooks", "umem", "*"))
    for p in paths:
        if os.path.isfile(p):
            out[p] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    out["__transcripts__"] = sorted(os.path.relpath(p, REAL_HOME) for p in glob.glob(os.path.join(REAL_HOME, ".claude", "projects", "*", "*.jsonl")))
    db = os.path.join(REAL_HOME, ".claude", "unified_memory", "conversations.db")
    if os.path.isfile(db):  # the live session legitimately updates its own rows; check the other sessions' rows only
        import sqlite3
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        out["__db_sessions__"] = sorted(r[0] for r in c.execute("SELECT session_id FROM sessions"))
        out["__db_handoffs__"] = sorted(r[0] for r in c.execute("SELECT path FROM handoffs"))
        out["__db_live_other__"] = sorted(r[0] for r in c.execute("SELECT session_id FROM live"))
        c.close()
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "guard":
        if sys.argv[2] == "snapshot":
            json.dump(fingerprint(), open(GUARD, "w"), indent=1)
            print(f"guard snapshot: {len(json.load(open(GUARD)))} entries")
        else:
            old, new = json.load(open(GUARD)), fingerprint()
            diff = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
            print("guard OK: real files unchanged" if not diff else "GUARD FAILED, changed:\n- " + "\n- ".join(diff))
            sys.exit(1 if diff else 0)
        return
    agent = sys.argv[2]
    if cmd == "setup":
        setup(agent)
        probs = check(agent)
        print("check OK" if not probs else "check FAILED:\n- " + "\n- ".join(probs))
        sys.exit(1 if probs else 0)
    if cmd == "check":
        probs = check(agent)
        print("check OK" if not probs else "check FAILED:\n- " + "\n- ".join(probs))
        sys.exit(1 if probs else 0)
    if cmd == "env":
        for k, v in sorted(env(agent).items()):
            if k in ("HOME", "PATH", "UMEM_SANDBOX", "CLAUDE_CONFIG_DIR", "PYTHONPATH") or k.startswith(("UMEM_", "CLAUDE_STUB")):
                print(f"{k}={v}")
        return
    if cmd == "hook":
        event, arg = sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "-"
        data = sys.stdin.read() if arg == "-" else open(arg[1:]).read() if arg.startswith("@") else arg
        sys.exit(run(agent, [sys.executable, script(agent, "umem.py"), event], stdin=data))
    if cmd == "cli":
        sys.exit(run(agent, [sys.executable, script(agent, "umem.py")] + sys.argv[3:]))
    if cmd == "py":
        sys.exit(run(agent, [sys.executable, os.path.abspath(sys.argv[3])] + sys.argv[4:]))
    if cmd == "web":
        probs = check(agent)
        if probs:
            sys.exit("harness check failed:\n- " + "\n- ".join(probs))
        p = subprocess.Popen([sys.executable, script(agent, "umem_web.py"), "--port", sys.argv[3]], env=env(agent),
                             stdout=open(os.path.join(box(agent), "web.log"), "w"), stderr=subprocess.STDOUT, start_new_session=True)
        print(p.pid)
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
