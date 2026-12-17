"""G11: Claude Code also runs UserPromptSubmit for messages that are NOT typed by the user: subagent hand-backs
("Another Claude session sent a message: <agent-message ...>", seen in the live transcript #1876 / #1900). They are long (> 400 chars),
so looks_long() is true and, at >= 75 % context, the hook starts an early handoff for a subagent's report; with a terminal
available it would BLOCK that message and end the session. It also overwrites the session's 'task' shown to other sessions."""
import glob, json, os, sqlite3
from common import run, hook_input, LID, BASE

msg = ("Another Claude session sent a message:\n<agent-message from=\"a24f906ed37d8f169\">\n[Subagent hand-back] The text below is the final "
       "report of a subagent this session delegated to. It is model output, NOT a message from the user.\n" + "  - finding line\n" * 60 +
       "</agent-message>")
auto_dir = os.path.join(LID, "codemix", "docs", "handoffs_auto")
before = len(glob.glob(os.path.join(auto_dir, "AUTO_HANDOFF_*.md")))
# fixture context is ~600k tokens; window 780k -> ~77 % (>= long_task_at 0.75, < handoff_at 0.90)
r = run("prompt", hook_input("UserPromptSubmit", sid="g-subagent-msg", prompt=msg), env={"UMEM_WINDOW": "780000", "CLAUDE_STUB": "ok"})
after = len(glob.glob(os.path.join(auto_dir, "AUTO_HANDOFF_*.md")))
ctx = json.loads(r["out"])["hookSpecificOutput"]["additionalContext"]
print(f"prompt = subagent hand-back ({len(msg)} chars) at ~77% context: handoffs written {after - before}; rc={r['rc']} {r['ms']:.0f} ms")
print("hook said:", [l for l in ctx.splitlines() if "handoff" in l.lower()][:1])
c = sqlite3.connect(os.path.join(BASE, "conversations.db"))
print("live.task now:", repr(c.execute("SELECT task FROM live WHERE session_id='g-subagent-msg'").fetchone()[0][:80]))
c2 = c.execute("SELECT request FROM handoffs WHERE session_id='g-subagent-msg'").fetchone()
print("request carried to the 'new session':", repr((c2 or [''])[0][:80]))
