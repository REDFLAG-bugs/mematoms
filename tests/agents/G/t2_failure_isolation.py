"""G2: make every hook fail via inputs / env / filesystem; record rc, stdout, stderr.
Claude Code: exit 0 = OK (stdout JSON parsed); exit 2 = blocking error; any other code = non-blocking error shown to the user."""
import json, os, shutil, stat
from common import run, hook_input, show, BASE, LID, HOME

EVENTS = ["session-start", "prompt", "precompact", "session-end", "pre-tool", "post-tool"]
bad = []


def check(label, r, want_stdout_json=True):
    ok = r["rc"] == 0 and "Traceback" not in r["out"] and "Traceback" not in r["err"]
    if r["out"].strip() and want_stdout_json:
        try:
            json.loads(r["out"])
        except ValueError:
            ok = False
    show(("OK  " if ok else "FAIL") + " " + label, r, 160)
    if not ok:
        bad.append(label)


# 1. stdin variants
for ev in EVENTS:
    for name, raw in [("empty", ""), ("not-json", "{oops"), ("json-list", "[]"), ("json-null", "null"), ("json-string", '"x"'),
                      ("missing-fields", "{}"), ("bad-types", json.dumps({"session_id": 5, "transcript_path": 7, "cwd": 9, "prompt": 3,
                                                                           "tool_input": "x"}))]:
        check(f"{ev} stdin={name}", run(ev, None, raw=raw))
check("unknown event", run("bogus", {}))
check("no event arg", run("", {}))

# 2. prompt with a nonexistent cwd / transcript that is a directory / binary transcript
check("prompt cwd=/nonexistent", run("prompt", hook_input("UserPromptSubmit", cwd="/nonexistent/dir", prompt="hi")))
check("prompt transcript=dir", run("prompt", hook_input("UserPromptSubmit", transcript=HOME, prompt="hi")))
binp = os.path.join(os.environ["UMEM_SANDBOX"], "work", "binary.jsonl")
open(binp, "wb").write(os.urandom(200000))
check("prompt transcript=binary", run("prompt", hook_input("UserPromptSubmit", transcript=binp, prompt="hi")))
check("session-end transcript=binary", run("session-end", hook_input("SessionEnd", transcript=binp)))
check("prompt lone surrogate", run("prompt", None, raw='{"session_id":"s\\ud800","prompt":"x\\ud800","cwd":"%s","transcript_path":"/x"}' % LID))

# 3. env switches with bad values
check("UMEM_WINDOW=abc prompt", run("prompt", hook_input("UserPromptSubmit", prompt="hi"), env={"UMEM_WINDOW": "abc"}))
r = run("prompt", hook_input("UserPromptSubmit", prompt="hi"), env={"UMEM_WINDOW": "abc"})
print("   -> UMEM_WINDOW=abc: grounding printed?", "Grounding" in r["out"])

# 4. broken projects.json variants (restored afterwards)
conf_p = os.path.join(BASE, "projects.json")
orig = open(conf_p).read()
for name, body in [("missing", None), ("invalid-json", "{"), ("list", "[]"), ("entry-without-root", '{"projects":[{"name":"x"}]}'),
                   ("handoff_at-string", json.dumps(dict(json.loads(orig), handoff_at="ninety"))),
                   ("context_windows-list", json.dumps(dict(json.loads(orig), context_windows=[1]))),
                   ("projects-null", '{"projects": null}')]:
    if body is None:
        os.remove(conf_p)
    else:
        open(conf_p, "w").write(body)
    r1 = run("session-start", hook_input("SessionStart", source="startup"))
    r2 = run("prompt", hook_input("UserPromptSubmit", prompt="hello there"))
    check(f"projects.json={name} session-start", r1)
    check(f"projects.json={name} prompt", r2)
    print(f"   -> projects.json={name}: session-start context? {'additionalContext' in r1['out']}; prompt grounding? {'Grounding' in r2['out']}")
    open(conf_p, "w").write(orig)

# 5. unwritable store dir (chmod 555 on BASE) -> log() itself fails inside the except handler
log_p = os.path.join(BASE, "hook.log")
os.chmod(BASE, 0o555)
dbp = os.path.join(BASE, "conversations.db")
db_mode = os.stat(dbp).st_mode if os.path.exists(dbp) else None
try:
    for ev in EVENTS:
        check(f"BASE chmod 555 {ev}", run(ev, hook_input("x", prompt="hello", tool_input={"file_path": "/tmp/a"}, trigger="auto"),
                                          env={"UMEM_DRYRUN": "1", "CLAUDE_STUB": "fail"}))
    if db_mode is not None:
        os.chmod(dbp, 0o444)
        check("db read-only + BASE 555 prompt", run("prompt", hook_input("UserPromptSubmit", prompt="hello")))
        check("db read-only + BASE 555 post-tool", run("post-tool", hook_input("PostToolUse", tool_input={"file_path": "/tmp/a"})))
        os.chmod(dbp, db_mode)
finally:
    os.chmod(BASE, 0o755)

# 6. HOME unwritable entirely (HOME pointing at a read-only dir)
ro = os.path.join(os.environ["UMEM_SANDBOX"], "work", "rohome")
os.makedirs(ro, exist_ok=True)
os.chmod(ro, 0o555)
try:
    for ev in EVENTS:
        check(f"HOME read-only {ev}", run(ev, hook_input("x", prompt="hi", tool_input={"file_path": "/tmp/a"}), env={"HOME": ro}))
finally:
    os.chmod(ro, 0o755)

print("\nFAILED CASES:" if bad else "\nall cases exit 0 without traceback", *bad, sep="\n- ")
