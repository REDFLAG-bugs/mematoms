"""B-t09: no window opened -> the prompt is NOT blocked, so the old session does the request itself; but the handoff still says
'the next session will carry out first'. The next session's SessionStart injects that handoff, so the request can be run twice."""
import contextlib, io, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *
os.environ["CLAUDE_STUB"] = "empty"
REQ = "Launch the v5 training run on GPU 1 with the cleaned Vaani labels and push the config"
p = transcript([asst(930000)])
out, j = run_prompt(REQ, p, sid="replay00-0001")
print("prompt hook decision:", (j or {}).get("decision", "none (prompt goes through to THIS session)"))
print("note to this session:", j["hookSpecificOutput"]["additionalContext"].split("\n")[1][:200])
time.sleep(1.1)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    umem.session_start({"session_id": "replay00-0002", "cwd": LID, "source": "startup"}, umem.project(LID))
ctx = json.loads(buf.getvalue())["hookSpecificOutput"]["additionalContext"]
hit = [l for l in ctx.splitlines() if REQ in l]
check("a later new session should not be told to carry out a request the old session already handled", not hit, hit[0][:160] if hit else "")
