"""precompact(): trigger auto / manual / missing / odd, with and without UMEM_MANUAL; stub claude ok."""
import sys, os, glob; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ["CLAUDE_STUB"] = "ok"
for trig, manual in (("auto", None), ("manual", None), (None, None), ("AUTO", None), ("manual", "1"), (None, "1")):
    fresh()
    os.environ.pop("UMEM_MANUAL", None)
    if manual:
        os.environ["UMEM_MANUAL"] = manual
    d = {"session_id": "trig0001-x", "transcript_path": REAL, "cwd": os.path.join(HOME, "LID"), "hook_event_name": "PreCompact"}
    if trig is not None:
        d["trigger"] = trig
    _, out = capture(umem.precompact, d, lid())
    files = glob.glob(os.path.join(auto_dir(), "AUTO_HANDOFF_*.md"))
    print(f"trigger={trig!r:9} UMEM_MANUAL={manual!r:5} -> handoffs={len(files)} stdout={out.strip()[:110]!r}")
