"""E12: pre-tool warns only for edits by live, not-ended sessions in the last 3 h. Check the boundary and the 12 h
last_seen rule of the prompt block."""
from ecommon import *

fresh("t08")
X = proj_dir("X")
try:
    a = sleeper()
    prompt("aaaaaaaa-old", X, "long training babysit", a)
    f = os.path.join(X, "b.py")
    for label, kw in (("2h59m55s ago", dict(hours=2, minutes=59, seconds=55)), ("3h00m05s ago", dict(hours=3, seconds=5))):
        c = umem.db(); c.execute("DELETE FROM touches"); c.execute("INSERT INTO touches VALUES ('aaaaaaaa-old', ?, ?)", (os.path.realpath(f), ago(**kw))); c.commit(); c.close()
        show(f"edit {label}: warning", bool(tool("bbbbbbbb", X, "pre", f)))
    # the prompt block hides a live session idle for > 12 h, although its PID is alive
    c = umem.db(); c.execute("UPDATE live SET last_seen=? WHERE session_id='aaaaaaaa-old'", (ago(hours=12, minutes=1),)); c.commit(); c.close()
    show("live session idle 12h01m (pid alive) listed to others", "aaaaaaaa" in ctx(prompt("bbbbbbbb", X, "hi", sleeper())))
    # timestamps are naive local time strings: show what is stored
    show("stored ts format (no timezone)", q("SELECT ts FROM touches")[0][0])
finally:
    cleanup()
