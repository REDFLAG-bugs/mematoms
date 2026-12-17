"""Real concurrency, no monkeypatching: fire the prompt hook and the session-end hook for the same session at the same
moment (what happens when the user types and quits quickly, or two hooks overlap), 20 rounds. Count duplicate index rows."""
from _common import *
fresh_db()
tr = os.path.join(WORK, "race2.jsonl")
shutil.copy(FIX, tr)
data = {"session_id": "race2", "transcript_path": tr, "cwd": LID, "prompt": "hello", "reason": "exit"}
bad = 0; locked = 0
for i in range(20):
    ps = [subprocess.Popen([sys.executable, UMEM, ev], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
          for ev in ("prompt", "session-end", "prompt")]
    for p in ps:
        p.stdin.write(json.dumps(data)); p.stdin.close()
    for p in ps:
        p.wait()
    k = counts("race2")
    n = sqlite3.connect(DB).execute("SELECT n_msgs FROM sessions WHERE session_id='race2'").fetchone()[0]
    if k["idx"] != n:
        bad += 1
        print(f"  round {i}: idx rows {k['idx']} for {n} messages")
log = [l for l in hooklog_tail(10**6) if "locked" in l]
print(f"rounds with duplicated index rows: {bad}/20; 'database is locked' lines in hook.log: {len(log)}")
check("concurrent hooks never duplicate the index", bad == 0)
done()
