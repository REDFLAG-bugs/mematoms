"""F-08: front-end behaviour, running the page's own JS in node with a fake DOM (tests/F/frontend_cases.js):
d3 CDN unreachable, /api/graph returning 500, side-panel paging, out-of-order responses, redraw/simulation counts.
Also a direct check that the page loads d3 from a CDN with no integrity attribute and no local fallback.
Run: python3 $S/harness.py py F $S/tests/F/t08_frontend.py"""
import glob, json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, HOME, TESTDIR
import umem

PORT = 8807
NODE = os.environ.get("NODE") or shutil.which("node") or (sorted(glob.glob("/Users/*/.nvm/versions/node/*/bin/node")) or [""])[-1]
PAGE = os.path.join(HOME, ".claude", "hooks", "umem", "umem_web.html")
src = open(PAGE).read()
print("script tags:", re.findall(r"<script[^>]*src=[^>]*>", src))
print("integrity attribute present:", "integrity=" in src, "| local fallback for d3:", "window.d3 ||" in src or "d3.min.js\"" in src.replace(
    "cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js\"", ""))
print("calls to .stop() on old simulations:", len(re.findall(r"\.stop\(\)", src)))
tp = os.path.join(os.path.dirname(HOME), "work", "second.jsonl")   # a 2nd small session so the race case has two atoms
open(tp, "w").write(json.dumps({"type": "user", "timestamp": "2026-10-29T08:00:00Z", "message": {"content": "second session"}}) + "\n")
PROJ = {"_root": os.path.join(HOME, "LID"), "name": "LID code-switch ASR"}
umem.archive(tp, "t08-second-session", PROJ, PROJ["_root"])
pid = start(PORT)
try:
    for mode in ("nod3", "graph500", "paging", "race", "redraws"):
        out = subprocess.run([NODE, os.path.join(TESTDIR, "frontend_cases.js"), PAGE, str(PORT), mode], capture_output=True, text=True,
                             timeout=60)
        print(f"--- {mode}\n{out.stdout.strip()}{out.stderr.strip()[-300:]}")
finally:
    stop(pid)
    umem.archive(os.devnull, "t08-second-session", PROJ, PROJ["_root"])
