"""E7: others() is not filtered by project. Sessions in other projects are listed, and only the 6 newest are shown,
so busy unrelated projects can push a same-project session (the one that matters for file clashes) out of the list."""
import time
from ecommon import *

fresh("t05")
X, Y = proj_dir("X"), proj_dir("Y")
try:
    me = sleeper()
    prompt("xxxxxxxx-same", X, "same project: editing the decoder", sleeper())
    time.sleep(1.1)
    for i in range(6):
        prompt(f"y{i}yyyyyy-other", Y, f"other project Y task {i}: write slides", sleeper())
    time.sleep(1.1)
    out = ctx(prompt("bbbbbbbb-me", X, "status?", me))
    block = out.split("Other live Claude sessions", 1)[1]
    print("Other-sessions block seen by session B in project X:")
    print("Other live Claude sessions" + block)
    show("project-Y sessions listed", block.count(" Y ("))
    show("same-project session xxxxxxxx listed", "xxxxxxxx" in block)
    show("total live other sessions in DB", len(umem.others(dict(session_id="bbbbbbbb-me"))))
finally:
    cleanup()
