"""Stress touch_index(): N processes in N projects call it at the same moment (read-modify-write of PROJECTS.md,
which is truncated by open(path, 'w') before being rewritten). Count lost project lines."""
import sys, os, time, subprocess; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
N, ROUNDS = 40, 5
child = tmp("touch_child.py")
open(child, "w").write("import sys, time, umem\nt = float(sys.argv[2])\nwhile time.time() < t: pass\n"
                       "umem.touch_index({'_root': '/fake/proj' + sys.argv[1], 'name': 'p' + sys.argv[1]}, 'race test')\n")
for r in range(ROUNDS):
    fresh()
    go = time.time() + 1.5
    ps = [subprocess.Popen([sys.executable, child, str(i), str(go)]) for i in range(N)]
    for p in ps: p.wait()
    lines = [l for l in open(os.path.join(BASE, "PROJECTS.md")).read().splitlines() if l.startswith("- ")]
    print(f"round {r}: PROJECTS.md has {len(lines)}/{N} project lines (lost {N - len(lines)})")
fresh()

print("\nRealistic: PROJECTS.md already lists 50 old projects; only 3 sessions end at the same moment; 20 rounds")
bad = 0
for r in range(20):
    fresh()
    open(os.path.join(BASE, "PROJECTS.md"), "w").write("# Projects\n\n" + "\n".join(f"- 2026-01-01 00:00 old{i} `/old/{i}` — x" for i in range(50)) + "\n")
    go = time.time() + 1.0
    ps = [subprocess.Popen([sys.executable, child, str(i), str(go)]) for i in range(3)]
    for p in ps: p.wait()
    lines = [l for l in open(os.path.join(BASE, "PROJECTS.md")).read().splitlines() if l.startswith("- ")]
    old = sum("`/old/" in l for l in lines)
    if old < 50 or len(lines) < 53:
        bad += 1
        print(f"  round {r}: {len(lines)} lines, old projects kept {old}/50")
print(f"rounds with lost lines: {bad}/20")
fresh()
