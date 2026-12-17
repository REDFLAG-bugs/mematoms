"""raw/*.txt.xz correctness; growth of raw/, INDEX.md, sessions.log, PROJECTS.md over many handoffs; what
session_start shows once sessions.log is over 1 MB (it reads only the first 10**6 chars)."""
import sys, os, glob, lzma, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ["CLAUDE_STUB"] = "ok"
fresh()
d = {"session_id": "grow0001-x", "transcript_path": REAL, "cwd": os.path.join(HOME, "LID")}
path, _ = umem.handoff(d, lid(), "test")
raw = glob.glob(os.path.join(auto_dir(), "raw", "*.xz"))[0]
txt = lzma.open(raw, "rt", encoding="utf-8").read()
check("raw .txt.xz decompresses and equals conversation()", txt == umem.conversation(REAL), f"{os.path.getsize(raw)} bytes xz, {len(txt)} chars")
print("  `xz -dc` readable:", os.popen(f"xz -dc '{raw}' 2>&1 | head -c 120").read() if os.system("which xz >/dev/null 2>&1") == 0 else "xz CLI not installed; python lzma OK")

# Same long session compacting 5 times: each handoff stores the WHOLE conversation again
fresh()
import time
base = [json.loads(l) for l in open(REAL)]
tp = tmp("growing.jsonl")
sizes = []
for k in range(5):
    with open(tp, "w") as fh:
        for _ in range(k + 1):
            for r in base: fh.write(json.dumps(r) + "\n")
    umem.handoff(dict(d, transcript_path=tp, session_id=f"grow000{k}-x"), lid(), "test")
    sizes.append(sum(os.path.getsize(f) for f in glob.glob(os.path.join(auto_dir(), "raw", "*.xz"))))
print("  raw/ total bytes after each of 5 compactions of one growing session:", sizes)

# sessions.log > 1 MB
fresh()
store = lid()["store"]; os.makedirs(store, exist_ok=True)
with open(os.path.join(store, "sessions.log"), "w") as fh:
    for i in range(3500):
        fh.write(f"- 2026-01-{i % 28 + 1:02d} 10:00 session old{i:05d} (prompt_input_exit, 12 prompts, cwd /x): first “" + "x" * 150 + "” … last “" + "y" * 100 + "”\n")
    fh.write("- 2026-10-29 09:00 session NEWEST01 context full (auto-compact) → `/x/AUTO_HANDOFF_NEWEST.md`\n")
print(f"  sessions.log size: {os.path.getsize(os.path.join(store, 'sessions.log')) / 1e6:.2f} MB")
_, out = capture(umem.session_start, {"session_id": "s", "cwd": os.path.join(HOME, "LID")}, lid())
ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
sec = ctx.split("## Recent sessions in this project\n")[1].split("\n\n## ")[0]
check("session_start 'Recent sessions' shows the newest line", "NEWEST01" in sec)
print("  what it shows instead:\n    " + "\n    ".join(l[:110] for l in sec.splitlines()))
fresh()
