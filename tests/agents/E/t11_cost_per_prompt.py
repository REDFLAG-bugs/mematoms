"""E15: database work and time per prompt (UserPromptSubmit) and per Edit (pre + post), counted with an SQL trace.
Uses the real 7 MB fixture transcript for the prompt hook, so archive() re-stores the whole conversation."""
import collections, time
from ecommon import *

fresh("t11")
X = proj_dir("X")
FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fixtures", "real_session.jsonl")
stats = collections.Counter()
_db = umem.db


def traced_db():
    c = _db()
    stats["connections (each runs the CREATE ... IF NOT EXISTS script)"] += 1
    c.set_trace_callback(lambda s: stats.update([s.split()[0].upper() + (" fts" if " fts" in s[:40] else "")]))
    return c


umem.db = traced_db
try:
    me, other = sleeper(), sleeper()
    prompt("oooooooo", X, "other session", other)
    for n in (1, 2, 3):
        stats.clear()
        set_pid(me)
        t0 = time.time()
        out = run_hook(umem.prompt, dict(session_id="ffffffff-fix", cwd=X, prompt=f"prompt {n}", transcript_path=FIX), umem.project(X))
        dt = time.time() - t0
        print(f"prompt {n}: {dt:.2f} s; statements:", dict(stats))
    print("messages archived:", q("SELECT n_msgs, text_bytes, stored_bytes FROM sessions WHERE session_id='ffffffff-fix'"))
    f = os.path.join(X, "e.py")
    stats.clear(); t0 = time.time()
    tool("ffffffff-fix", X, "pre", f); tool("ffffffff-fix", X, "post", f)
    print(f"one Edit (pre+post): {(time.time() - t0) * 1000:.1f} ms; statements:", dict(stats))
    # time register() alone vs archive() alone
    t0 = time.time(); umem.register(dict(session_id="ffffffff-fix", cwd=X), umem.project(X), task="t"); r = time.time() - t0
    t0 = time.time(); umem.archive(FIX, "ffffffff-fix", umem.project(X), X); a = time.time() - t0
    print(f"register(): {r * 1000:.1f} ms   archive() of the fixture: {a:.2f} s")
finally:
    cleanup()

# a long session: 3000 messages of ~600 chars (about 1.8 MB of text) -> what each new prompt costs
big = transcript("big", [f"message {i} " + "decode the code-switch eval set with beam 4 and report WER " * 10 for i in range(3000)])
umem.db = _db
umem.archive(big, "gggggggg-big", umem.project(X), X)
umem.db = traced_db
stats.clear(); set_pid(sleeper()); t0 = time.time()
run_hook(umem.prompt, dict(session_id="gggggggg-big", cwd=X, prompt="one more prompt", transcript_path=big), umem.project(X))
print(f"3000-message session, one prompt: {time.time() - t0:.2f} s; statements:", {k: v for k, v in stats.items() if k != '--'})
cleanup()
