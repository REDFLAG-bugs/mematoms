"""Handoff file-name collisions (stamp has seconds) and parallel handoffs from many sessions."""
import sys, os, glob, time, sqlite3, subprocess; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ["CLAUDE_STUB"] = "ok"

def same_second_pair(d1, d2, req1, req2):
    fresh()
    while time.time() % 1 > 0.5:   # start early in a second so both calls share it
        time.sleep(0.01)
    p1, _ = umem.handoff(d1, lid(), "first", request=req1)
    p2, _ = umem.handoff(d2, lid(), "second", request=req2)
    files = glob.glob(os.path.join(auto_dir(), "AUTO_HANDOFF_*.md"))
    idx = open(os.path.join(auto_dir(), "INDEX.md")).read().strip().splitlines()
    rows = sqlite3.connect(umem.DB).execute("SELECT path, reason, request FROM handoffs").fetchall()
    body = open(p2).read()
    print(f"  same path: {p1 == p2}; files on disk: {len(files)}; INDEX lines: {len(idx)}; db handoff rows: {rows and [(os.path.basename(r[0]), r[1], r[2]) for r in rows]}")
    print(f"  surviving file says request: {[l for l in body.splitlines() if 'Request carried' in l]}")
    for l in idx: print("   INDEX:", l)

print("A) same session, two handoffs in the same second (e.g. '++' prompt early handoff and auto-compact overlapping)")
d = {"session_id": "same0001-aaaa", "transcript_path": REAL, "cwd": os.path.join(HOME, "LID")}
same_second_pair(d, d, "request A", "request B")
print("B) two DIFFERENT sessions without session_id in the same second")
same_second_pair({"transcript_path": REAL}, {"transcript_path": REAL}, "from session X", "from session Y")
print("C) two different sessions whose ids share the first 8 chars")
same_second_pair({"session_id": "abcd1234-0000", "transcript_path": REAL}, {"session_id": "abcd1234-ffff", "transcript_path": REAL}, "X", "Y")

print("D) 12 sessions in 12 different projects hand off in parallel (stub claude sleeps 2 s) -> PROJECTS.md lines")
fresh()
procs = []
for i in range(12):
    cwd = tmp(f"proj{i:02d}"); os.makedirs(cwd, exist_ok=True)
    data = json.dumps({"session_id": f"par{i:05d}-x", "trigger": "auto", "cwd": cwd, "transcript_path": REAL})
    env = dict(os.environ, CLAUDE_STUB="slow", CLAUDE_STUB_SLEEP="2")
    procs.append(subprocess.Popen([sys.executable, umem.__file__, "precompact"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env))
    procs[-1].stdin.write(data); procs[-1].stdin.close()
for p in procs: p.wait()
lines = [l for l in open(os.path.join(BASE, "PROJECTS.md")).read().splitlines() if l.startswith("- ")]
hand = glob.glob(os.path.join(BASE, "projects", "*", "handoffs", "AUTO_HANDOFF_*.md"))
errs = [l for l in hooklog().splitlines() if "error" in l]
print(f"  handoff files: {len(hand)}/12; PROJECTS.md project lines: {len(lines)}/12; hook errors: {errs[:3]}")
