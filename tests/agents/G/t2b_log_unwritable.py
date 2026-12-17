"""G2b: when the error logger itself cannot write (hook.log read-only, e.g. disk full / permissions), the exception escapes main():
traceback on stderr and exit code 1 (Claude Code shows a non-blocking hook error). Also shows what hook.log recorded for the
silent projects.json failures of t2."""
import os
from common import run, hook_input, show, BASE

log_p = os.path.join(BASE, "hook.log")
print("hook.log tail (from t2 runs):")
print("".join(open(log_p).readlines()[-12:]) if os.path.exists(log_p) else "(no hook.log)")
dbp = os.path.join(BASE, "conversations.db")
open(log_p, "a").close()
modes = {p: os.stat(p).st_mode for p in (log_p, dbp, BASE)}
os.chmod(log_p, 0o444)
os.chmod(dbp, 0o444)
os.chmod(BASE, 0o555)
try:
    for ev in ("session-start", "prompt", "session-end", "post-tool"):
        r = run(ev, hook_input("x", prompt="hello", tool_input={"file_path": "/tmp/a"}))
        show(ev, r, 400)
        print("   stdout is valid hook output?", r["out"].strip().startswith("{"), "| traceback in stderr?", "Traceback" in r["err"])
finally:
    for p, m in modes.items():
        os.chmod(p, m)
