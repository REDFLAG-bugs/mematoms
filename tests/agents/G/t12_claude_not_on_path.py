"""G12: `claude` lives only in ~/.nvm/.../bin on this Mac. If Claude Code is started from an app / IDE whose PATH lacks nvm, the
hook's `claude -p` call fails. Check the hook degrades to the mechanical fallback and says so (PATH without the stub dir and
without nvm; no real claude is reachable)."""
import glob, os
from common import run, hook_input, LID

auto_dir = os.path.join(LID, "codemix", "docs", "handoffs_auto")
r = run("precompact", hook_input("PreCompact", sid="g-nopath", trigger="auto"), env={"PATH": "/usr/bin:/bin", "UMEM_DRYRUN": "1"})
print(f"rc={r['rc']} {r['ms']:.0f} ms stdout={r['out'][:160]!r}")
newest = max(glob.glob(os.path.join(auto_dir, "AUTO_HANDOFF_*g-nopath*.md")), key=os.path.getmtime)
print("handoff 'Reason' line:", open(newest).read().splitlines()[2][:160])
print("hook.log:", [l.strip() for l in open(os.path.join(os.environ["HOME"], ".claude/unified_memory/hook.log")) if "g-nopath" in l][-2:])
