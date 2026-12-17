"""Archive the same session twice; re-archive after the transcript grew and after it shrank; empty session."""
import itertools
from _common import *
fresh_db()
P = proj()
lines = open(FIX, encoding="utf-8").read().splitlines(True)
r1 = umem.archive(FIX, "fixture", P, LID); c1 = counts()
r2 = umem.archive(FIX, "fixture", P, LID); c2 = counts()
print("archive #1", r1, c1); print("archive #2", r2, c2)
check("same session twice: counts unchanged", c1 == c2 and c1["idx"] == r1[0] == c1["fts_docs"], f"{c1} vs {c2}")
rc, out, err = cli("search", "Odia", "-n", "50")
hits = [l for l in out.splitlines() if l.startswith("[")]
check("search after double archive: no duplicate hits", len(hits) == len(set(hits)), f"{len(hits)} hits")

# grow: first half, then full
half = os.path.join(WORK, "grow.jsonl")
open(half, "w", encoding="utf-8").writelines(lines[: len(lines) // 2])
ra = umem.archive(half, "grow", P, LID); ca = counts("grow")
open(half, "w", encoding="utf-8").writelines(lines)
rb = umem.archive(half, "grow", P, LID); cb = counts("grow")
print("grow half", ra, ca, "full", rb, cb)
check("re-archive after growth: idx rows == messages", cb["idx"] == rb[0] and cb["sessions"] == 1)

# shrink (e.g. transcript rewritten / a different file archived under the same id)
open(half, "w", encoding="utf-8").writelines(lines[: len(lines) // 4])
rs = umem.archive(half, "grow", P, LID); cs = counts("grow")
c = sqlite3.connect(DB)
mx = c.execute("SELECT max(seq) FROM idx WHERE session_id='grow'").fetchone()[0]
check("re-archive after shrink: no stale seq beyond message list", mx == rs[0] - 1, f"max seq {mx}, msgs {rs[0]}")

# FTS doc count over all: fixture + grow
allc = counts()
check("fts rows == idx rows overall", allc["fts_docs"] == allc["idx"], str(allc))

# empty: transcript with only tool traffic / reminders
emp = write_jsonl(os.path.join(WORK, "empty.jsonl"), [
    {"type": "user", "timestamp": "2026-10-29T10:00:00Z", "cwd": LID, "message": {"content": "<system-reminder>x</system-reminder>"}},
    {"type": "user", "timestamp": "2026-10-29T10:00:01Z", "cwd": LID, "message": {"content": [{"type": "tool_result", "content": "out"}]}},
    {"type": "assistant", "timestamp": "2026-10-29T10:00:02Z", "cwd": LID, "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}]}}])
re_ = umem.archive(emp, "empty", P, LID)
check("all-filtered session: archive returns 0 and stores no row", re_ == (0, 0, 0) and counts("empty")["sessions"] == 0, str(re_))
# previously archived session whose transcript now filters to nothing -> old archive is deleted
umem.archive(emp, "grow", P, LID)
check("re-archive of a non-empty session with an all-filtered file DELETES the old archive (data loss)",
      counts("grow")["sessions"] == 1, str(counts("grow")))
rc, out, err = cli("sessions")
print(out)
done()
