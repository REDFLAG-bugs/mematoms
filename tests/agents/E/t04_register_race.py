"""E6: register() under concurrency.
Part 1: 8 processes x 60 register() calls (4 sessions, 2 processes each racing on the same session id) -> errors? rows?
Part 2: deterministic lost update. register() reads the row (SELECT), then calls claude_pid() (a ps walk, ~10-50 ms in real
life) and only then writes INSERT OR REPLACE. Any write by another hook of the same session in that gap is overwritten."""
import time
from ecommon import *

base = fresh("t04")
X = proj_dir("X")
worker = os.path.join(base, "worker.py")
open(worker, "w").write(f"""
import sys, os, time, umem
umem.BASE = {base!r}; umem.DB = os.path.join(umem.BASE, 'conversations.db')
umem.claude_pid = lambda: os.getpid()
sid, k = sys.argv[1], int(sys.argv[2])
proj = umem.project({X!r})
err = 0
for i in range(60):
    try:
        umem.register(dict(session_id=sid, cwd={X!r}), proj, task=f'{{sid}} worker {{k}} prompt {{i}}', ended=(i % 7 == 0))
    except Exception as e:
        err += 1; print('ERR', repr(e))
print('worker', sid, k, 'errors', err)
""")
umem.db().close()
t0 = time.time()
procs = [subprocess.Popen([sys.executable, worker, f"s{n}", str(k)], stdout=subprocess.PIPE, text=True) for n in range(4) for k in range(2)]
outs = [p.communicate()[0] for p in procs]
print("".join(outs).strip())
show("wall time for 480 register() calls in 8 processes (s)", round(time.time() - t0, 2))
show("live rows", q("SELECT session_id, pid, substr(task,1,30) FROM live ORDER BY session_id"))

# Part 2: deterministic interleaving
fresh("t04b")
p = sleeper()
prompt("eeeeeeee-race", X, "first task", None)  # pid NULL row (claude_pid failed once)
real_pid = p


def racing_pid():
    # while prompt's register() sits between its SELECT and INSERT, SessionEnd of the same session finishes
    c = umem.db(); c.execute("UPDATE live SET ended=? WHERE session_id='eeeeeeee-race'", (umem.now(),)); c.commit(); c.close()
    show("  ended set by SessionEnd in the gap", q("SELECT ended FROM live WHERE session_id='eeeeeeee-race'"))
    return real_pid


umem.claude_pid = racing_pid
umem.register(dict(session_id="eeeeeeee-race", cwd=X), umem.project(X), task="late prompt")
show("after prompt's INSERT OR REPLACE: ended", q("SELECT ended FROM live WHERE session_id='eeeeeeee-race'"))
cleanup()
