"""F-01: every endpoint with missing / bad params, other HTTP methods, path traversal, odd paths.
Run: python3 $S/harness.py py F $S/tests/F/t01_endpoints.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, show
import umem

PORT = 8801
c = umem.db()
SID = c.execute("SELECT session_id FROM sessions ORDER BY n_msgs DESC").fetchone()[0]
c.close()
pid = start(PORT)
try:
    print("== session endpoint")
    show("no id", PORT, "/api/session")
    show("empty id", PORT, "/api/session?id=")
    show("unknown id", PORT, "/api/session?id=does-not-exist")
    show("id prefix (CLI accepts prefixes)", PORT, f"/api/session?id={SID[:8]}")
    show("good id", PORT, f"/api/session?id={SID}&count=2")
    show("start non-numeric", PORT, f"/api/session?id={SID}&start=abc")
    show("count non-numeric", PORT, f"/api/session?id={SID}&count=1e3")
    show("start negative", PORT, f"/api/session?id={SID}&start=-5&count=7")
    show("count negative", PORT, f"/api/session?id={SID}&count=-1")
    show("count huge", PORT, f"/api/session?id={SID}&count=99999999999999999999")
    show("start huge", PORT, f"/api/session?id={SID}&start=99999999999999999999")
    show("start empty string", PORT, f"/api/session?id={SID}&start=")
    print("== search endpoint")
    show("no q", PORT, "/api/search")
    show("bad FTS: unbalanced quote", PORT, "/api/search?q=%22abc")
    show("bad FTS: lone AND", PORT, "/api/search?q=AND")
    show("bad FTS: column filter", PORT, "/api/search?q=nosuchcol:abc")
    show("bad FTS: bare *", PORT, "/api/search?q=*")
    show("bad FTS: parens", PORT, "/api/search?q=(a")
    show("FTS punctuation-only", PORT, "/api/search?q=%3C%3E")
    show("NEAR()", PORT, "/api/search?q=NEAR(session%20memory)")
    print("== paths / traversal")
    for p in ("/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "/umem_web.py", "/umem.py", "//api/graph", "/api/graph/", "/API/GRAPH",
              "/index.html", "/api/graph?x=../../", "/..%2fumem.py", "/?file=../../etc/passwd"):
        show("path", PORT, p)
    print("== methods")
    for m in ("HEAD", "POST", "OPTIONS", "PUT", "DELETE"):
        show("method", PORT, "/api/graph", method=m, body="x" if m in ("POST", "PUT") else None)
finally:
    stop(pid)
