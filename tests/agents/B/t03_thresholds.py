"""B-t03: trigger boundaries (0.75 / 0.90, length 20/21, ++ forms, slash commands, long prompts). Stub claude = empty (fast)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
os.environ["CLAUDE_STUB"] = "empty"
W = 1_000_000
LONGTXT = "Please refactor the decoder and benchmark all checkpoints end to end on the dev set today"  # 2+ keywords, >60


def trig(tokens, text):
    p = transcript([asst(tokens)])
    out, j = run_prompt(text, p)
    a = "handoff written" in out or '"block"' in out
    return a, (ctx_line(j) or out[:120])


cases = [
    (900000, "x" * 20, False, "90.0% and 20 chars"),
    (900000, "x" * 21, True, "90.0% and 21 chars"),
    (899999, "x" * 300, False, "89.9999% and 300 chars"),
    (750000, LONGTXT, True, "75.0% and long-looking"),
    (749999, LONGTXT, False, "74.9999% and long-looking"),
    (750000, "x" * 401, True, "75% and 401 chars (no keywords)"),
    (750000, "x" * 400, False, "75% and 400 chars"),
    (10000, "++", True, "'++' alone at 1%"),
    (10000, "++   ", True, "'++   ' at 1%"),
    (10000, "   ++ run the eval", True, "leading spaces then ++"),
    (10000, "run the eval ++ now", False, "++ in the middle"),
    (10000, "+++ run the eval", True, "'+++' (third + kept in request)"),
    (10000, "++c++ is the language I want", True, "prompt about C++ starting with ++"),
    (920000, "/compact", False, "/compact at 92%"),
    (920000, "/compact keep the WER numbers and job ids", None, "/compact with instructions at 92%"),
    (920000, "/model claude-sonnet-5-5[1m]", None, "/model switch at 92%"),
    (920000, "yes go ahead and do that now", None, "plain 'yes go ahead' reply at 92%"),
]
for tok, text, want, label in cases:
    got, line = trig(tok, text)
    tag = "info" if want is None else ("PASS" if got == want else "FAIL")
    print(f"[{tag}] {label:42} trigger={got!s:5} :: {line}")

# '++' alone: what request does the handoff carry?
a0, _ = list_auto()
p = transcript([asst(10000)])
out, j = run_prompt("++", p)
a1, _ = list_auto()
new = [f for f in a1 if f not in a0]
body = open(os.path.join(auto_dir(), new[-1])).read() if new else ""
print("'++' alone -> request line in handoff:", [l for l in body.splitlines() if "Request carried" in l] or "none (request is empty)")
print("'++' alone -> note:", ctx_line(j), "|", (j or {}).get("hookSpecificOutput", {}).get("additionalContext", "").split("\n")[1][:160])

# very long prompt: 120 kB request -> sizes
req = "Please do the following. " + ("Line of a pasted log with numbers 0.379 WER /tmp/x\n" * 2400)
p = transcript([asst(800000)])
out, j = run_prompt(req, p)
a2, _ = list_auto()
new = [f for f in a2 if f not in a1]
print(f"120 kB prompt at 80%: trigger={'handoff written' in out}; prompt len {len(req)}; handoff file {os.path.getsize(os.path.join(auto_dir(), new[-1])) if new else 0} bytes")
import umem as U
captured = {}
U.open_terminal_orig = U.open_terminal
cmd = f"cd x && claude " + __import__('shlex').quote("Continue ... " + req)
print(f"   new-session shell command would be {len(cmd)} chars long (one AppleScript string / one argv to claude)")
