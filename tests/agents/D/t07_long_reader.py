"""A long-running reader (e.g. `umem.py sessions | less` paused, a web UI query, a backup) holds a read lock.
The DB uses the default rollback journal (not WAL), so a writer cannot commit until the reader finishes.
Measure what the prompt and session-end hooks do while a reader holds the lock for 75 s."""
from _common import *
fresh_db()
P = proj()
tr = os.path.join(WORK, "reader.jsonl"); shutil.copy(FIX, tr)
umem.archive(tr, "reader", P, LID)
print("journal_mode:", sqlite3.connect(DB).execute("PRAGMA journal_mode").fetchone()[0])
holder = subprocess.Popen([sys.executable, "-c", f"""
import sqlite3, time
c = sqlite3.connect({DB!r}, isolation_level=None)
c.execute('BEGIN'); c.execute('SELECT count(*) FROM idx').fetchone()
print('reader holds lock', flush=True); time.sleep(75); c.execute('COMMIT')"""], stdout=subprocess.PIPE, text=True)
print(holder.stdout.readline().strip())
n0 = len(hooklog_tail(10**6))
data = {"session_id": "reader", "transcript_path": tr, "cwd": LID, "prompt": "next step please", "reason": "exit"}
rc, out, err, dt = hook("prompt", data)
print(f"prompt hook: rc={rc} took {dt:.1f}s, stdout {len(out)} chars")
print("hook.log:", hooklog_tail(10**6)[n0:])
check("prompt hook returns quickly while a reader is active", dt < 5, f"{dt:.1f}s")
holder.kill()
done()
