"""G8: archive() deletes a session's search index in one transaction and re-inserts it in a second one after LZMA compression.
If Claude Code kills the prompt hook at its 10 s timeout between the two (long session), the session is left with NO search
rows (convo blob kept). Uses the 25 MB text-heavy transcript made by t3c."""
import os, sqlite3
from common import run, hook_input, BASE, WORK

tr = os.path.join(WORK, "texty_25mb.jsonl")
assert os.path.exists(tr), "run t3c_latency_25mb.py first"
sid = "g-killed-archive"
dbp = os.path.join(BASE, "conversations.db")


def counts():
    c = sqlite3.connect(dbp)
    n_idx = c.execute("SELECT count(*) FROM idx WHERE session_id=?", (sid,)).fetchone()[0]
    n_convo = c.execute("SELECT count(*) FROM convo WHERE session_id=?", (sid,)).fetchone()[0]
    n_sess = c.execute("SELECT n_msgs FROM sessions WHERE session_id=?", (sid,)).fetchone()
    c.close()
    return n_idx, n_convo, n_sess


r = run("session-end", hook_input("SessionEnd", sid=sid, transcript=tr), timeout=120)
print(f"full archive via session-end: {r['ms']:.0f} ms; idx rows, convo rows, sessions.n_msgs = {counts()}")
r = run("prompt", hook_input("UserPromptSubmit", sid=sid, transcript=tr, prompt="next step?"), env={"UMEM_EARLY_HANDOFF": "0"}, timeout=10)
print(f"prompt hook killed at 10 s: {r['timed_out']}; idx rows, convo rows, sessions.n_msgs = {counts()}")
