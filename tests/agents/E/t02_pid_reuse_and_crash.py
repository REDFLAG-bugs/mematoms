"""E2/E3: a session crashes without SessionEnd; later its PID belongs to an unrelated process.
We cannot force the OS to reuse a PID, so we simulate the end state: the crashed session's row holds a PID that is now an
unrelated live process (our own `sleep 300`)."""
from ecommon import *

fresh("t02")
X = proj_dir("X")
f = os.path.join(X, "train.py"); open(f, "w").write("x=1\n")
try:
    me = sleeper()
    # --- crash without SessionEnd: the pid simply dies
    p_crash = sleeper()
    prompt("cccccccc-crash", X, "retrain v4 on GPU 1", p_crash)
    tool("cccccccc-crash", X, "post", f)
    show("before crash, B sees C", "cccccccc" in ctx(prompt("bbbbbbbb-live", X, "status?", me)))
    kill(p_crash)
    show("after crash (pid dead), B sees C", "cccccccc" in ctx(prompt("bbbbbbbb-live", X, "status?", me)))
    show("after crash, B pre-tool warning on train.py", repr(tool("bbbbbbbb-live", X, "pre", f)))
    show("C row after crash (ended stays NULL forever)", q("SELECT pid, ended FROM live WHERE session_id='cccccccc-crash'"))

    # --- PID reuse: the dead PID is now an unrelated process (simulated by pointing the row at another sleep)
    unrelated = sleeper()
    c = umem.db(); c.execute("UPDATE live SET pid=? WHERE session_id='cccccccc-crash'", (unrelated,)); c.commit(); c.close()
    out = ctx(prompt("bbbbbbbb-live", X, "status?", me))
    show("PID now used by `sleep 300` (not claude): B sees C as live", "cccccccc" in out)
    print("   ", [l for l in out.splitlines() if "cccccccc" in l])
    show("B pre-tool on train.py with reused PID", tool("bbbbbbbb-live", X, "pre", f))
    show("pid_alive() checks only that *some* process has the PID", subprocess.run(["ps", "-o", "command=", "-p", str(unrelated)],
                                                                                  capture_output=True, text=True).stdout.strip())
    # PID owned by another user (launchd, pid 1): os.kill raises PermissionError -> treated as dead
    show("pid_alive(1) (launchd, owned by root)", umem.pid_alive(1))
finally:
    cleanup()
