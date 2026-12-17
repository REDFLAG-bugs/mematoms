"""E1: claude_pid() returns None -> pid NULL row. Is it ever listed, warned about, or cleaned up?"""
import re
from ecommon import *

fresh("t01")
X = proj_dir("X")
f = os.path.join(X, "model.py"); open(f, "w").write("x=1\n")
try:
    me = sleeper()
    # session A: claude_pid() could not find claude (None)
    prompt("aaaaaaaa-null", X, "train the tokenizer on all of Vaani", None)
    tool("aaaaaaaa-null", X, "post", f)
    show("live row of A", q("SELECT session_id, pid, ended, task FROM live WHERE session_id='aaaaaaaa-null'"))
    # session B (normal, pid alive) asks
    out = prompt("bbbbbbbb-live", X, "what is going on?", me)
    show("B sees A in 'Other live Claude sessions'?", "aaaaaaaa" in ctx(out))
    show("B pre-tool on model.py (A edited it 1 s ago)", repr(tool("bbbbbbbb-live", X, "pre", f)))
    # A keeps prompting: does a later prompt fill in the pid once claude_pid works?
    prompt("aaaaaaaa-null", X, "second prompt", me)
    show("A pid after a later prompt where claude_pid() works", q("SELECT pid FROM live WHERE session_id='aaaaaaaa-null'"))
    # is there any cleanup code at all?
    src = open(umem.__file__).read()
    show("DELETE statements on live/touches in umem.py", re.findall(r"DELETE FROM (live|touches)[^\"]*", src) or "none")
    c = umem.db(); c.execute("UPDATE live SET last_seen=? WHERE session_id='aaaaaaaa-null'", (ago(days=90),)); c.commit(); c.close()
    prompt("bbbbbbbb-live", X, "later", me)
    show("A row still present after it is 90 days old and other prompts ran", q("SELECT count(*) FROM live WHERE session_id='aaaaaaaa-null'"))
finally:
    cleanup()
