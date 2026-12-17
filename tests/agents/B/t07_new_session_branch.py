"""B-t07: the 'new terminal + block + kill' branch, with everything that would touch the real machine faked:
open_terminal -> fake (rc 0), claude_pid -> fake pid, subprocess.Popen inside umem -> recorder. Then the real open_terminal()
is called with subprocess.run faked, to inspect the exact osascript text (shell + AppleScript quoting)."""
import os, re, shlex, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
os.environ["CLAUDE_STUB"] = "ok"

calls = {"open": [], "popen": []}
real_open_terminal, real_popen, real_run = umem.open_terminal, umem.subprocess.Popen, umem.subprocess.run
umem.open_terminal = lambda root, text: calls["open"].append((root, text)) or 0
umem.claude_pid = lambda: 999999
umem.subprocess.Popen = lambda *a, **k: calls["popen"].append(a[0]) if a[0][0] == "/bin/sh" else real_popen(*a, **k)
p = transcript([asst(930000)])
sid = "blockbranch-0001"
out, j = run_prompt("Please refactor the decoder; then benchmark all checkpoints", p, sid=sid,
                    env={"UMEM_NEW_SESSION": "1", "UMEM_KILL": "1"})
umem.subprocess.Popen = real_popen
print("hook stdout:", out)
check("decision is block", (j or {}).get("decision") == "block")
check("new window got the request", calls["open"] and "benchmark all checkpoints" in calls["open"][0][1], calls["open"][0][1][-120:] if calls["open"] else "")
check("kill scheduled for fake pid only", calls["popen"] and len(calls["popen"]) == 1 and "kill -TERM 999999" in calls["popen"][0][-1], str(calls["popen"]))
c = umem.db()
print("live row after block:", c.execute("SELECT session_id, ended, task FROM live WHERE session_id=?", (sid,)).fetchone())
c.close()

# --- exact osascript text from the real open_terminal(), subprocess.run faked (nothing is executed)
seen = []
class R: returncode = 0
umem.subprocess.run = lambda argv, **k: seen.append(argv) or R()
evil = ["it's done; rm -rf ~ #", 'say "hi" $(touch /tmp/pwn) `id` \\n', "line one\nline two\n; echo injected",
        "எல்லா test set-லும் eval ஓட்டு", "emoji 🚀 done", "tab\there and bell\x07 and formfeed\x0c"]
for term in ("Apple_Terminal", "iTerm.app"):
    os.environ["TERM_PROGRAM"] = term
    for req in evil:
        seen.clear()
        real_open_terminal("/Users/x/My Project's dir", "Continue ... " + req)
        script = seen[0][2]
        lit = re.search(r'(?:do script|write text) (".*")', script, re.S).group(1)
        cmd = json.loads(lit)                       # what AppleScript would see IF it decoded JSON escapes
        toks = shlex.split(cmd)                      # what the shell would run
        safe = toks[:2] == ["cd", "/Users/x/My Project's dir"] and toks[2] == "&&" and toks[3] == "claude" and len(toks) == 5 \
            and toks[4] == "Continue ... " + req
        bad = sorted(set(re.findall(r"\\(u[0-9a-fA-F]{4}|[bf])", lit)))   # escapes AppleScript string literals do not have
        print(f"  {term:14} {req[:32]!r:36} shell-safe={safe}  json-only escapes in AppleScript literal: {bad[:4] or 'none'}")
    del os.environ["TERM_PROGRAM"]
umem.subprocess.run = real_run
os.environ["TERM_PROGRAM"] = "Apple_Terminal"
seen.clear(); umem.subprocess.run = lambda argv, **k: seen.append(argv) or R()
real_open_terminal("/r", "Continue ... எல்லா")
umem.subprocess.run = real_run; del os.environ["TERM_PROGRAM"]
print("  osascript -e text for a Tamil request:\n    " + seen[0][2].replace("\n", "\n    "))
# the REAL text handoff() sends for a plain-ASCII request (it wraps the request in curly quotes “ ”)
os.environ["TERM_PROGRAM"] = "Apple_Terminal"
seen.clear(); umem.subprocess.run = lambda argv, **k: seen.append(argv) or R()
real_open_terminal(calls["open"][0][0], calls["open"][0][1])
umem.subprocess.run = real_run; del os.environ["TERM_PROGRAM"]
print("  plain ASCII request, exact AppleScript sent:\n    ..." + seen[0][2][-170:].replace("\n", "\n    "))
