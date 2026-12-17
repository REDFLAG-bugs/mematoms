"""Small edge cases: prompt hook before the transcript file exists; queries starting with '-'; transcript emptied
(0 bytes) after it was archived; `show` / `sessions` ordering when timestamps are missing."""
from _common import *
fresh_db()
P = proj()
n0 = len(hooklog_tail(10**6))
rc, out, err, dt = hook("prompt", {"session_id": "brandnew", "transcript_path": os.path.join(WORK, "not_yet.jsonl"), "cwd": LID, "prompt": "hi"})
new = hooklog_tail(10**6)[n0:]
print("prompt hook, transcript not written yet: rc", rc, "log:", [l[20:120] for l in new])
check("first prompt of a new session does not log an error", not new)

rc, out, err = cli("search", "-Odia"); print("search -Odia rc", rc, err.strip().splitlines()[-1][:80])
rc, out, err = cli("search", "--", "-Odia"); print("search -- -Odia rc", rc, (err.strip().splitlines() or [''])[-1][:80])

tr = write_jsonl(os.path.join(WORK, "emptied.jsonl"), [user("important decision text about Odia")])
umem.archive(tr, "emptied", P, LID)
open(tr, "w").close()                                       # transcript truncated / rewritten empty
rc, out, err, dt = hook("prompt", {"session_id": "emptied", "transcript_path": tr, "cwd": LID, "prompt": "x"})
print("after the transcript became empty, sessions:", counts("emptied"))
check("an emptied transcript does not erase its archived copy", counts("emptied")["sessions"] == 1)

recs = [{"type": "user", "cwd": LID, "message": {"content": "no timestamp prompt"}}]
umem.archive(write_jsonl(os.path.join(WORK, "nots.jsonl"), recs), "nots", P, LID)
rc, out, err = cli("sessions"); print("sessions with a timestamp-less record:", out.strip().replace("\n", " | "), err.strip()[-60:])
check("sessions lists a session without timestamps", rc == 0 and "nots" in out)
done()
