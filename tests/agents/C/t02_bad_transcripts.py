"""precompact (trigger auto) with bad transcripts: key missing, file missing, unreadable, directory, empty,
non-UTF-8 bytes, lone surrogate. Reports: exception (what main() would log), handoff written?, raw written?"""
import sys, os, glob, stat; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ["CLAUDE_STUB"] = "ok"

good = [user("Please check the WER on the eval set"), asst("WER is 0.379 on eval (from /tmp/eval.log).")]
cases = {}
cases["key missing"] = None
cases["file missing"] = tmp("does_not_exist.jsonl")
p = write_transcript(tmp("unreadable.jsonl"), good); os.chmod(p, 0); cases["unreadable (chmod 000)"] = p
cases["directory"] = os.path.dirname(p)
cases["empty file"] = write_transcript(tmp("empty.jsonl"), [])
cases["non-UTF-8 byte in a tool output line"] = write_transcript(tmp("latin1.jsonl"), good,
    [b'{"type":"user","message":{"role":"user","content":[{"type":"tool_result","content":"caf\xe9 \xff\xfe log"}]}}\n'])
cases["lone surrogate in user text (JSON escape)"] = write_transcript(tmp("surrogate.jsonl"), good,
    [b'{"type":"user","timestamp":"2026-10-29T10:01:00","message":{"role":"user","content":"emoji cut \\ud83d here"}}\n'])
for name, tp in cases.items():
    fresh()
    d = {"session_id": "bad00001-x", "cwd": os.path.join(HOME, "LID"), "trigger": "auto"}
    if tp is not None:
        d["transcript_path"] = tp
    try:
        _, out = capture(umem.precompact, d, lid())
        err = None
    except Exception as e:  # main() catches and logs this as "precompact error: ..."
        err, out = repr(e)[:160], ""
    hand = glob.glob(os.path.join(auto_dir(), "AUTO_HANDOFF_*.md"))
    raw = glob.glob(os.path.join(auto_dir(), "raw", "*.xz"))
    body = open(hand[0]).read() if hand else ""
    print(f"--- {name}\n    exception: {err}\n    handoff files: {len(hand)}  raw files: {len(raw)} (raw bytes {[os.path.getsize(r) for r in raw]})"
          f"\n    method line: {body.splitlines()[2][:90] if hand else '-'}\n    stdout: {out.strip()[:100]!r}")
os.chmod(cases["unreadable (chmod 000)"], 0o644)
