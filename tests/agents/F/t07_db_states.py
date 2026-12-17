"""F-07: web view when the DB is missing, corrupt, or locked by another process (e.g. ingest-all's VACUUM, a long archive).
The sandbox DB is moved aside and restored.  Run: python3 $S/harness.py py F $S/tests/F/t07_db_states.py [lock_seconds=40]"""
import os, shutil, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, req, show, DB

PORT = 8806
HOLD = int(sys.argv[1]) if len(sys.argv) > 1 else 40
bak = DB + ".t07bak"
shutil.copy(DB, bak)
pid = start(PORT)
try:
    os.remove(DB)
    print("DB missing:")
    show("  /api/graph", PORT, "/api/graph")
    print(f"  DB file re-created by a GET request: {os.path.exists(DB)} ({os.path.getsize(DB)} bytes)")
    open(DB, "wb").write(b"this is not sqlite" * 100)
    print("DB corrupt:")
    show("  /api/graph", PORT, "/api/graph")
    show("  /api/search", PORT, "/api/search?q=x")
    show("  / (page)", PORT, "/")
    shutil.copy(bak, DB)
    print(f"DB locked: another process holds an EXCLUSIVE lock for {HOLD} s")
    locker = subprocess.Popen([sys.executable, "-c", "import sqlite3, sys, time; c = sqlite3.connect(sys.argv[1], isolation_level=None); "
                               "c.execute('BEGIN EXCLUSIVE'); print('locked', flush=True); time.sleep(int(sys.argv[2]))", DB, str(HOLD)],
                              stdout=subprocess.PIPE, text=True)
    locker.stdout.readline()
    res = {}

    def page():
        time.sleep(1)
        res["page"] = req(PORT, "/", timeout=120)
    th = threading.Thread(target=page)
    th.start()
    st, h, b, ms = req(PORT, "/api/graph", timeout=120)
    print(f"  /api/graph -> {st} after {ms / 1000:.1f} s, body {b[:80]!r}")
    th.join()
    print(f"  GET / (static page) sent 1 s later -> {res['page'][0]} after {res['page'][3] / 1000:.1f} s")
    locker.wait()
    show("  /api/graph after the lock is released", PORT, "/api/graph")
finally:
    stop(pid)
    shutil.copy(bak, DB)
    os.remove(bak)
    print("original sandbox DB restored")
