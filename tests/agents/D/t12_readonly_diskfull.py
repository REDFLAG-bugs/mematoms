"""Read-only DB file, read-only store directory (+ read-only hook.log, as on a full or read-only disk), and a simulated
disk-full during archive (SQLITE_FULL via max_page_count). Do hooks raise into the session? What state is left?"""
import stat
from _common import *
P = proj()
tr = os.path.join(WORK, "ro.jsonl"); shutil.copy(FIX, tr)
data = {"session_id": "rosess", "transcript_path": tr, "cwd": LID, "prompt": "continue", "reason": "exit"}
LOG = os.path.join(umem.BASE, "hook.log")

def hooks(label):
    print(f"== {label}")
    res = []
    for ev in ("session-start", "prompt", "session-end", "post-tool"):
        d = dict(data, tool_input={"file_path": "/x/y.py"})
        n0 = len(hooklog_tail(10**6))
        rc, out, err, dt = hook(ev, d)
        tb = err.strip().splitlines()[-1] if "Traceback" in err else ""
        print(f"  {ev:13} rc={rc} {dt:4.1f}s stdout={len(out):5d} {'TRACEBACK: ' + tb if tb else 'stderr clean'}  log+{[l[20:100] for l in hooklog_tail(10**6)[n0:]]}")
        res.append(rc == 0 and not tb)
    return all(res)

fresh_db(); umem.archive(tr, "rosess", P, LID)
os.chmod(DB, 0o444)
ok = hooks("DB file chmod 444")
check("hooks stay silent (rc 0, no traceback) with a read-only DB file", ok)
rc, out, err = cli("search", "Odia"); print("  CLI search on read-only DB: rc", rc, out.strip()[:60])
os.chmod(DB, 0o644)

open(LOG, "a").close()
os.chmod(LOG, 0o444); os.chmod(umem.BASE, 0o555)
try:
    ok = hooks("store dir chmod 555 + hook.log chmod 444 (read-only / full disk)")
finally:
    os.chmod(umem.BASE, 0o755); os.chmod(LOG, 0o644)
check("hooks stay silent (rc 0, no traceback) when even hook.log cannot be written", ok)

# disk full in the middle of archive(): first transaction (delete old index) commits, second (insert) fails
fresh_db(); umem.archive(tr, "rosess", P, LID)
before = counts("rosess")
real_connect = sqlite3.connect
def small_connect(*a, **k):
    c = real_connect(*a, **k)
    pc = c.execute("PRAGMA page_count").fetchone()[0]
    c.execute(f"PRAGMA max_page_count={pc + 2}")            # ~8 kB of room left
    return c
grown = os.path.join(WORK, "ro_grown.jsonl"); shutil.copy(tr, grown)
with open(grown, "a", encoding="utf-8") as fh:
    for i in range(200):
        fh.write(json.dumps(asst("new reply %d " % i + " ".join("tok%d_%d" % (i, j) for j in range(60)))) + "\n")
sqlite3.connect = small_connect
try:
    umem.archive(grown, "rosess", P, LID); err = None
except Exception as e:
    err = repr(e)
finally:
    sqlite3.connect = real_connect
after = counts("rosess")
print(f"== simulated disk full during archive: {err}\n  before {before}\n  after  {after}")
rc, out, _ = cli("search", "Odia"); rc2, out2, _ = cli("sessions")
print("  sessions lists it:", "rosess" in out2, "| search 'Odia' finds it:", "rosess" in out)
check("a failed archive leaves the previous archive searchable (atomic)", after["idx"] == before["idx"], "index rows deleted, blob + session row kept")
done()
