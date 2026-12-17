"""E4: resumed session (claude -r: same session_id, new PID). E5: the same session id open in two terminals."""
from ecommon import *

fresh("t03")
X = proj_dir("X")
f = os.path.join(X, "eval.py"); open(f, "w").write("x=1\n")
try:
    me = sleeper()
    # ---------- resume after a clean exit
    p1 = sleeper()
    set_pid(p1); run_hook(umem.session_start, dict(session_id="rrrrrrrr-resume", cwd=X), umem.project(X))
    prompt("rrrrrrrr-resume", X, "decode the eval set", p1)
    set_pid(p1); run_hook(umem.session_end, dict(session_id="rrrrrrrr-resume", cwd=X, transcript_path=transcript("rrrrrrrr-resume")), umem.project(X))
    kill(p1)
    show("after SessionEnd", q("SELECT pid, ended IS NOT NULL FROM live WHERE session_id='rrrrrrrr-resume'"))
    p2 = sleeper()  # `claude -r rrrrrrrr` runs in a new process
    set_pid(p2); run_hook(umem.session_start, dict(session_id="rrrrrrrr-resume", cwd=X, source="resume"), umem.project(X))
    prompt("rrrrrrrr-resume", X, "now rerun the decode with beam 4", p2)
    tool("rrrrrrrr-resume", X, "post", f)
    show(f"resumed (new pid {p2}); row", q("SELECT pid, ended FROM live WHERE session_id='rrrrrrrr-resume'"))
    show("B sees the resumed session", "rrrrrrrr" in ctx(prompt("bbbbbbbb-live", X, "status?", me)))
    show("B pre-tool on eval.py the resumed session just edited", repr(tool("bbbbbbbb-live", X, "pre", f)))

    # ---------- same session id in two terminals at once
    t1, t2 = sleeper(), sleeper()
    prompt("tttttttt-twin", X, "terminal 1: fix the dataloader", t1)
    prompt("tttttttt-twin", X, "terminal 2: write the report", t2)
    show("twin row (one pid, last task wins)", q("SELECT pid, task FROM live WHERE session_id='tttttttt-twin'"))
    tool("tttttttt-twin", X, "post", f)  # terminal 1 edits eval.py
    show("terminal 2 pre-tool on eval.py edited by terminal 1 (same sid)", repr(tool("tttttttt-twin", X, "pre", f)))
    show("terminal 2 sees terminal 1 in its prompt context", "terminal 1" in ctx(prompt("tttttttt-twin", X, "terminal 2 again", t2)))
    kill(t1)  # terminal 1 is closed; SessionEnd of terminal 1 fires
    set_pid(t1); run_hook(umem.session_end, dict(session_id="tttttttt-twin", cwd=X, transcript_path=transcript("x")), umem.project(X))
    show("terminal 2 still running; B sees twin session", "tttttttt" in ctx(prompt("bbbbbbbb-live", X, "status?", me)))
    show("twin row now", q("SELECT pid, ended FROM live WHERE session_id='tttttttt-twin'"))
finally:
    cleanup()
