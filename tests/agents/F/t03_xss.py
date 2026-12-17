"""F-03: HTML escaping / XSS. Archives sessions whose text, project name, cwd, task, handoff and session id carry HTML payloads,
renders the side panel with the page's own JS (node + fake DOM, tests/F/render_page.js) and parses the produced HTML.
Run: python3 $S/harness.py py F $S/tests/F/t03_xss.py      (needs node; set NODE=/path/to/node if not found)"""
import glob, json, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, HOME, TESTDIR
from _html5tok import start_tags
import umem

PORT = 8803
NODE = os.environ.get("NODE") or shutil.which("node") or (sorted(glob.glob(os.path.expanduser("/Users/*/.nvm/versions/node/*/bin/node"))) or [""])[-1]
PAGE = os.path.join(HOME, ".claude", "hooks", "umem", "umem_web.html")
work = os.path.join(os.path.dirname(HOME), "work", "xss")
os.makedirs(work, exist_ok=True)

TEXT = ['zzqxpayload <script>alert("t1")</script> <img src=x onerror=alert("t2")> </div><img src=x onerror=alert("t3")>',
        'zzqxpayload " onmouseover="alert(1)" ${alert("t5")} `backtick` \' onmouseover=\'alert("t6")\'']
ID_TEXT = ['zzqxpayload " src=x onerror=alert("t4") data-x=1', 'plain reply']
PROJ = {"_root": os.path.join(HOME, "LID"), "name": 'Proj "q" \'s <img src=x onerror=alert("p1")>'}
CWD = '/tmp/<svg onload=alert("c1")>/"quoted"'
SIDS = ["xss-normal-session-0001", '<img x="-crafted-session-id']   # second: an 8-char prefix that opens a quoted attribute


def transcript(path, texts):
    with open(path, "w") as fh:
        for i, t in enumerate(texts):
            fh.write(json.dumps({"type": "user" if i % 2 == 0 else "assistant", "timestamp": f"2026-10-2{i}T10:00:00Z", "cwd": CWD,
                                 "message": {"content": t} if i % 2 == 0 else {"content": [{"type": "text", "text": t}]}}) + "\n")
    return path


for sid in SIDS:
    umem.archive(transcript(os.path.join(work, f"s{SIDS.index(sid)}.jsonl"), TEXT if sid == SIDS[0] else ID_TEXT), sid, PROJ, CWD)
c = umem.db()
with c:
    c.execute("INSERT OR REPLACE INTO live VALUES (?,?,?,?,?,?,?,?,?)", (SIDS[0], PROJ["_root"], PROJ["name"], CWD, os.getpid(),
              "2026-10-20 10:00:00", "2026-10-20 10:05:00", 'task <img src=x onerror=alert("k1")> "x"', None))
    c.execute("INSERT OR REPLACE INTO handoffs VALUES (?,?,?,?,?,?)", ('/h/<img src=x onerror=alert("h1")>.md', SIDS[0], PROJ["_root"],
              "2026-10-20 10:06:00", 'reason<script>alert("h2")</script>', 'req "<img src=x onerror=alert(\'h3\')>"'))
c.close()


OK = {"h2", "div", "span", "p", "br", "button", "b"}


def dangerous(markup):
    return [(tag, a) for tag, a in start_tags(markup) if tag not in OK or any(k.startswith("on") or k == "src" for k, _ in a)]


pid = start(PORT)
try:
    results = {}
    for sid in SIDS:
        out = subprocess.run([NODE, os.path.join(TESTDIR, "render_page.js"), PAGE, str(PORT), sid, "zzqxpayload"],
                             capture_output=True, text=True, timeout=60).stdout
        results[sid] = json.loads(out)
        if "fatal" in results[sid]:
            print("node fatal:", results[sid])
            continue
        for part in ("session_html", "search_html", "stats_html"):
            print(f"session id {sid!r:<36} {part:<13} elements a browser would create that are not plain markup: "
                  f"{dangerous(results[sid][part]) or 'none'}")
    hits = results[SIDS[1]]["search_html"]
    i = hits.find('<img x="')
    print("\nsearch-panel HTML around the crafted id:\n  ", hits[i:i + 200] if i >= 0 else "(not found)")
    s0 = results[SIDS[0]]["session_html"]
    print("\nsession-panel HTML for payload session (first 700 chars):\n  ", s0[:700])
finally:
    stop(pid)
    for sid in SIDS:   # remove the payload rows again
        umem.archive(transcript(os.path.join(work, "empty.jsonl"), []), sid, PROJ, CWD)
    c = umem.db()
    with c:
        c.execute("DELETE FROM live WHERE session_id=?", (SIDS[0],))
        c.execute("DELETE FROM handoffs WHERE session_id=?", (SIDS[0],))
    c.close()
