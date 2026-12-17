"""F-05: graph cache invalidation. Does a newly archived / deleted session show up, and does a live session whose process died
stop being 'live'?  Run: python3 $S/harness.py py F $S/tests/F/t05_cache.py"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, req, HOME
import umem

PORT = 8805
work = os.path.join(os.path.dirname(HOME), "work", "cache")
os.makedirs(work, exist_ok=True)
PROJ = {"_root": os.path.join(HOME, "LID"), "name": "LID code-switch ASR"}


def graph():
    st, h, b, ms = req(PORT, "/api/graph")
    return json.loads(b), ms


def node(g, sid):
    return next((n for n in g["nodes"] if n["id"] == sid), None)


tp = os.path.join(work, "new.jsonl")
open(tp, "w").write(json.dumps({"type": "user", "timestamp": "2026-10-29T09:00:00Z", "message": {"content": "cache probe alpha"}}) + "\n")
sleeper = subprocess.Popen(["/bin/sleep", "300"])
pid = start(PORT)
try:
    g, ms = graph()
    print(f"before: {len(g['nodes'])} nodes ({ms:.0f} ms)")
    umem.archive(tp, "cache-new-session", PROJ, PROJ["_root"])
    g, ms = graph()
    print(f"after archiving a new session: present={node(g, 'cache-new-session') is not None} ({ms:.0f} ms, nodes {len(g['nodes'])})")
    c = umem.db()
    with c:
        c.execute("INSERT OR REPLACE INTO live VALUES (?,?,?,?,?,?,?,?,?)", ("cache-live", PROJ["_root"], PROJ["name"], "/x", sleeper.pid,
                  "2026-10-29 09:00:00", "2026-10-29 09:01:00", "probe task", None))
    c.close()
    g, ms = graph()
    print(f"live row with a running pid {sleeper.pid}: live={node(g, 'cache-live')['live']}")
    sleeper.kill()
    sleeper.wait()
    time.sleep(0.5)
    print(f"process {sleeper.pid} killed; pid_alive now = {umem.pid_alive(sleeper.pid)}")
    for i in range(3):
        g, ms = graph()
        print(f"  poll {i + 1}: graph still says live={node(g, 'cache-live')['live']} (built {g['stats']['built']}, {ms:.1f} ms)")
        time.sleep(1)
    c = umem.db()
    with c:
        c.execute("INSERT INTO touches VALUES ('unrelated','/tmp/any','2026-10-29 09:02:00')")
    c.close()
    g, ms = graph()
    print(f"after an unrelated DB write: live={node(g, 'cache-live')['live']} (rebuilt {g['stats']['built']})")
    umem.archive(os.devnull, "cache-new-session", PROJ, PROJ["_root"])   # empty transcript → deletes the session
    g, ms = graph()
    print(f"after deleting the archived session: present={node(g, 'cache-new-session') is not None}")
finally:
    stop(pid)
    sleeper.kill()
    c = umem.db()
    with c:
        c.execute("DELETE FROM live WHERE session_id='cache-live'")
        c.execute("DELETE FROM touches WHERE session_id='unrelated'")
    c.close()
