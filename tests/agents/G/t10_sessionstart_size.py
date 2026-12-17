"""G10: size of the SessionStart context with the REAL LID docs (copied read-only into a separate sandbox dir) and the real
MEMORY.md. umem caps it at 30 000 chars; Claude Code may cap hook additionalContext lower (10 000 chars is my recollection of
current Claude Code behaviour: UNVERIFIED). Caveman adds ~5 100 chars of its own at SessionStart (t9)."""
import json, os, shutil
from common import run, hook_input, HOME

src = "/Users/example/LID/codemix/docs"
dst_root = os.path.join(os.environ["UMEM_SANDBOX"], "work", "LIDcopy")
dst = os.path.join(dst_root, "codemix", "docs")
os.makedirs(dst, exist_ok=True)
for f in ("HANDOFF_2026-10-29.md", "decisions.md"):
    shutil.copy(os.path.join(src, f), os.path.join(dst, f))
conf_p = os.path.join(HOME, ".claude", "unified_memory", "projects.json")
orig = open(conf_p).read()
c = json.loads(orig)
c["projects"].append({"root": dst_root, "name": "LID copy", "handoff_globs": ["codemix/docs/HANDOFF_20*.md"],
                      "auto_handoff_dir": "codemix/docs/handoffs_auto", "decisions": "codemix/docs/decisions.md"})
open(conf_p, "w").write(json.dumps(c))
from umem import slug
mem_dir = os.path.join(HOME, ".claude", "projects", slug(os.path.realpath(dst_root)), "memory")
os.makedirs(mem_dir, exist_ok=True)
shutil.copy("/Users/example/.claude/projects/-Users-example-LID/memory/MEMORY.md", os.path.join(mem_dir, "MEMORY.md"))
try:
    r = run("session-start", hook_input("SessionStart", sid="g-size", cwd=dst_root, source="startup"))
    ctx = json.loads(r["out"])["hookSpecificOutput"]["additionalContext"]
    print(f"umem SessionStart additionalContext: {len(ctx)} chars ({r['ms']:.0f} ms); sections:")
    for line in ctx.splitlines():
        if line.startswith("#"):
            print("   ", line[:120])
    print(f"with caveman (~5149 chars from t9): ~{len(ctx) + 5149} chars injected at every session start")
finally:
    open(conf_p, "w").write(orig)
