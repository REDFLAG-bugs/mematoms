"""open_terminal(): the AppleScript built for each TERM_PROGRAM, with awkward roots / prompt texts. osascript is NOT run:
subprocess.run is faked and the script text is inspected. Checks: (1) the shell command survives shell parsing
(shlex.split round trip, and a real /bin/sh run with `claude` replaced by printf); (2) the AppleScript string literal
only uses escapes AppleScript knows (\\" \\\\ \\n \\r \\t) — json.dumps emits \\uXXXX for every non-ASCII character."""
import sys, os, re, json, shlex, subprocess; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
real_run = subprocess.run
got = {}
def fake_run(argv, **kw):
    if argv[0] == "osascript":
        got["script"] = argv[2]
        return subprocess.CompletedProcess(argv, 0, "", "")
    return real_run(argv, **kw)
umem.subprocess.run = fake_run

def applescript_literal(script):
    m = re.search(r'(?:do script|write text) ("(?:[^"\\]|\\.)*")', script)
    return m.group(1)

roots = {"plain": "/Users/u/LID", "space": "/Users/u/My Projects/LID", "quote": "/Users/u/it's \"x\"", "dollar+backtick": "/Users/u/$HOME/`id`",
         "tamil": "/Users/u/திட்டம்"}
prompts = {"precompact default": "Continue the previous session's work in LID code-switch ASR. Read the handoff /x/AUTO.md ... Then report the state briefly and wait for instructions.",
           "early handoff with request": "Continue ... Then carry out this request from the user, which they sent to the previous session: “re-run eval; don't touch GPU 1 — use $CUDA\\0”",
           "multi-line request": "Then carry out this request: “line one\nline two\n\nline 4”"}
os.environ["TERM_PROGRAM"] = "Apple_Terminal"   # in-process only; osascript is faked above
for rn, root in roots.items():
    for pn, pt in prompts.items():
        got.clear()
        rc = umem.open_terminal(root, pt)
        lit = applescript_literal(got["script"])
        cmd = json.loads(lit)                         # what json.dumps encoded
        ok_shell = shlex.split(cmd)[1] == root and shlex.split(cmd)[-1] == pt
        bad_esc = sorted(set(e for e in re.findall(r"\\(u[0-9a-fA-F]{4}|.)", lit) if e not in ('"', "\\", "n", "r", "t")))
        print(f"root={rn:16} prompt={pn:27} rc={rc} shell-quoting-ok={ok_shell} non-AppleScript escapes={bad_esc[:4]}")

print("\nExample AppleScript for the early-handoff prompt (Terminal):")
got.clear(); umem.open_terminal(roots["space"], prompts["early handoff with request"]); print(got["script"])
os.environ["TERM_PROGRAM"] = "iTerm.app"; got.clear(); umem.open_terminal(roots["plain"], prompts["precompact default"])
print("\niTerm script:\n" + got["script"])

print("\nShell layer, really executed by /bin/sh with `claude` swapped for printf (cd into a dir this test creates):")
d = tmp("we ird $HOME `id` it's")
os.makedirs(d, exist_ok=True)
cmd = f"cd {shlex.quote(d)} && claude {shlex.quote(prompts['early handoff with request'])}".replace("&& claude ", "&& pwd && printf '[%s]\\n' ")
print(real_run(["/bin/sh", "-c", cmd], capture_output=True, text=True).stdout)

print("Other TERM_PROGRAM values:")
for tp in ("vscode", "tmux", "WezTerm", "ghostty", "WarpTerminal", ""):
    os.environ["TERM_PROGRAM"] = tp; got.clear()
    print(f"  {tp!r:15} -> {umem.open_terminal('/x', 'y')} (osascript called: {'script' in got})")

print("\nosascript missing (e.g. hook running on Linux / over ssh with TERM_PROGRAM forwarded):")
def no_osa(argv, **kw):
    if argv[0] == "osascript": raise FileNotFoundError(2, "No such file or directory: 'osascript'")
    return real_run(argv, **kw)
umem.subprocess.run = no_osa; os.environ.update(TERM_PROGRAM="Apple_Terminal", UMEM_NEW_SESSION="1", UMEM_KILL="0", CLAUDE_STUB="ok")
fresh()
try:
    _, out = capture(umem.precompact, {"session_id": "osa00001", "trigger": "auto", "transcript_path": REAL, "cwd": os.path.join(HOME, "LID")}, lid())
    print("  stdout:", out)
except Exception as e:
    import glob
    print("  exception out of precompact (main() logs it, prints nothing):", repr(e), "| handoff files written:", len(glob.glob(os.path.join(auto_dir(), "AUTO_*.md"))))
fresh()
