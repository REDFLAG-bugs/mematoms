"""G6: one shared SQLite file for all sessions; db() connects with timeout=30 s, longer than the hook timeouts (10 / 15 / 20 s).
While another writer holds the lock (another session's long archive, `umem.py ingest-all` + VACUUM, the web UI), every hook
waits on it. Hold an EXCLUSIVE lock for 25 s and run each hook with its settings.json timeout."""
import os, sqlite3, threading, time
from common import run, hook_input, BASE

dbp = os.path.join(BASE, "conversations.db")
ready = threading.Event()


def holder():
    c = sqlite3.connect(dbp, timeout=5, isolation_level=None)
    c.execute("BEGIN EXCLUSIVE")
    ready.set()
    time.sleep(25)
    c.execute("COMMIT")
    c.close()


import sys
ORDER = [("session-start", 20), ("prompt", 10), ("post-tool", 10), ("pre-tool", 10), ("session-end", 15)]
if len(sys.argv) > 1 and sys.argv[1] == "prompt-first":
    ORDER = [("prompt", 10), ("post-tool", 10), ("session-start", 20)]
t = threading.Thread(target=holder)
t.start()
ready.wait()
for ev, limit in ORDER:
    r = run(ev, hook_input("x", sid="g-lock", prompt="hello there", tool_input={"file_path": "/tmp/g_lock.txt"}),
            env={"UMEM_EARLY_HANDOFF": "0"}, timeout=limit)
    print(f"{ev:14s} {r['ms']:7.0f} ms  limit {limit:2d} s  {'KILLED AT TIMEOUT' if r['timed_out'] else 'finished'}  rc={r['rc']}  "
          f"context out: {'additionalContext' in r['out']}")
    if not t.is_alive():
        print("   (lock released by now)")
t.join()
