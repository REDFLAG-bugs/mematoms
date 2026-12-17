"""archive() commits in TWO transactions (delete old index, then compress, then insert). Two archives of the same
session that overlap (prompt hook + session-end hook, or two prompt hooks) interleave like this:
   A: delete idx  |  B: delete idx  |  B: insert (N+1 msgs)  |  A: insert (N msgs)
Reproduced deterministically by running B from inside A's lzma.compress call (the gap between A's two transactions).
Then searched with the real CLI in a separate process."""
import lzma
from _common import *
fresh_db()
P = proj()
lines = open(FIX, encoding="utf-8").read().splitlines(True)
older = os.path.join(WORK, "older.jsonl"); newer = os.path.join(WORK, "newer.jsonl")
open(older, "w", encoding="utf-8").writelines(lines[:-60])   # A read the transcript a bit earlier: fewer messages
open(newer, "w", encoding="utf-8").writelines(lines)
umem.archive(newer, "race", P, LID)
real = lzma.compress
fired = []
def compress(*a, **k):
    if not fired:
        fired.append(1)
        print("  B archives (newer transcript) while A sits between its two transactions ->", umem.archive(newer, "race", P, LID))
    return real(*a, **k)
lzma.compress = compress
print("  A archives (older transcript) ->", umem.archive(older, "race", P, LID))
lzma.compress = real
c = sqlite3.connect(DB)
n_msgs = c.execute("SELECT n_msgs FROM sessions WHERE session_id='race'").fetchone()[0]
n_idx, mx = c.execute("SELECT count(*), max(seq) FROM idx WHERE session_id='race'").fetchone()
dup = c.execute("SELECT count(*) FROM (SELECT seq FROM idx WHERE session_id='race' GROUP BY seq HAVING count(*) > 1)").fetchone()[0]
print(f"  sessions.n_msgs={n_msgs}  idx rows={n_idx}  max seq={mx}  duplicated seqs={dup}  fts docs={counts()['fts_docs']}")
check("overlapping archives leave exactly one index row per message", n_idx == n_msgs and not dup)

rc, out, err = cli("search", "Odia", "-n", "50")
hits = [l for l in out.splitlines() if l.startswith("[")]
print(f"  search 'Odia': rc={rc}, {len(hits)} hit lines, {len(set(hits))} distinct")
check("search shows each hit once", len(hits) == len(set(hits)))
# find a word that occurs only in the tail messages (seq >= n_msgs) to trigger the stale-seq path
msgs = umem.messages(newer)
import re
word = None
for ts, role, t in msgs[n_msgs:]:
    for w in re.findall(r"[A-Za-z]{7,}", t):
        if not any(w.lower() in x[2].lower() for x in msgs[:n_msgs]):
            word = w; break
    if word: break
print("  word only in the newer tail:", word)
rc, out, err = cli("search", word)
print("  rc", rc, "stdout:", out[:200].strip(), "\n  stderr tail:", err.strip().splitlines()[-1:] )
check("search on a word from the tail does not crash", rc == 0 and "Traceback" not in err)
done()
