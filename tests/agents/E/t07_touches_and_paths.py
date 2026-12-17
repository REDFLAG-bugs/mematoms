"""E9-E11: touches table growth and query cost; which files are listed as 'editing'; path forms (symlink, relative,
case, NotebookEdit, Write of a new file)."""
import time
from ecommon import *

fresh("t07")
X = proj_dir("X")
try:
    me, a = sleeper(), sleeper()
    prompt("aaaaaaaa-edit", X, "refactor", a)
    f = os.path.join(X, "hot.py"); open(f, "w").write("x\n")
    for i in range(500):
        tool("aaaaaaaa-edit", X, "post", f)
    show("rows in touches after 500 edits of ONE file", q("SELECT count(*) FROM touches"))
    show("query plan of others() file lookup", q("EXPLAIN QUERY PLAN SELECT DISTINCT path FROM touches WHERE session_id=? ORDER BY ts DESC LIMIT 5", "x"))

    # grow to ~200k rows from 40 old sessions (no pruning exists), then time one prompt's others()
    c = umem.db()
    c.executemany("INSERT INTO touches VALUES (?,?,?)", ((f"old{i % 40:05d}", f"/p/file{i % 3000}.py", ago(days=i % 60)) for i in range(200_000)))
    c.commit(); c.close()
    for n in range(5):  # 5 live other sessions
        prompt(f"live{n}xxx", X, "work", sleeper())
        c = umem.db(); c.execute("UPDATE live SET session_id=? WHERE session_id=?", (f"old{n:05d}", f"live{n}xxx")); c.commit(); c.close()
    t0 = time.time(); umem.others(dict(session_id="me")); dt = time.time() - t0
    show("others() time with 200k touches rows and 6 live sessions (ms)", round(dt * 1000, 1))
    t0 = time.time(); tool("bbbbbbbb", X, "pre", "/p/file7.py"); show("pre-tool time (ms)", round((time.time() - t0) * 1000, 1))
    show("db size MB", round(os.path.getsize(umem.DB) / 1e6, 2))

    # which 5 files are shown? DISTINCT path ... ORDER BY ts DESC
    fresh("t07b")
    b = sleeper()
    prompt("dddddddd-order", X, "work", b)
    c = umem.db()
    c.execute("INSERT INTO touches VALUES ('dddddddd-order', '/p/newest.py', ?)", (ago(seconds=1),))
    c.execute("INSERT INTO touches VALUES ('dddddddd-order', '/p/newest.py', ?)", (ago(days=5),))
    for i in range(5):
        c.execute("INSERT INTO touches VALUES ('dddddddd-order', ?, ?)", (f"/p/mid{i}.py", ago(hours=1 + i)))
    c.commit(); c.close()
    o = [x for x in umem.others(dict(session_id="me")) if x["sid"] == "dddddddd-order"][0]
    show("files listed for a session whose newest edit is newest.py", o["files"])

    # path forms
    fresh("t07c")
    s = sleeper()
    prompt("pppppppp-path", X, "work", s)
    real = os.path.join(X, "real.py"); open(real, "w").write("x\n")
    link = os.path.join(X, "link.py")
    if not os.path.lexists(link):
        os.symlink(real, link)
    tool("pppppppp-path", X, "post", link)
    show("symlink: B pre-tool on real path warns", bool(tool("bbbbbbbb", X, "pre", real)))
    open(os.path.join(X, "Mixed.py"), "w").write("x\n")  # file exists; APFS is case-insensitive
    tool("pppppppp-path", X, "post", os.path.join(X, "Mixed.py"))
    show("case: B pre-tool on mixed.py (same file on case-insensitive APFS) warns", bool(tool("bbbbbbbb", X, "pre", os.path.join(X, "mixed.py"))))
    tool("pppppppp-path", X, "post", "rel.py")  # relative path, session cwd = X
    show("relative path stored as", q("SELECT path FROM touches WHERE path LIKE '%rel.py'"))
    show("hook process cwd", os.getcwd())
    nb = os.path.join(X, "nb.ipynb")
    tool("pppppppp-path", X, "post", nb, key="notebook_path", tool_name="NotebookEdit")
    show("NotebookEdit: B pre-tool warns", bool(tool("bbbbbbbb", X, "pre", nb, key="notebook_path", tool_name="NotebookEdit")))
    new = os.path.join(X, "brand_new.py")
    show("Write of a new file: pre-tool output (nobody touched it)", repr(tool("pppppppp-path", X, "pre", new, tool_name="Write")))
    tool("pppppppp-path", X, "post", new, tool_name="Write")
    show("Write of a new file: B pre-tool warns afterwards", bool(tool("bbbbbbbb", X, "pre", new)))
    show("Read tool also has file_path: post-tool would record a READ as an edit if the matcher includes Read",
         (tool("pppppppp-path", X, "post", os.path.join(X, "only_read.py"), tool_name="Read"),
          q("SELECT count(*) FROM touches WHERE path LIKE '%only_read.py'")))
finally:
    cleanup()
