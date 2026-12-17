"""Which 'continuing after DNN' does summarise() tell the summariser, for odd decisions.md files?
claude -p is replaced by a fake that records its stdin (no stub call needed)."""
import sys, os, re, glob, subprocess; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
seen = {}
real_run = subprocess.run
def fake_run(argv, **kw):
    if argv[:1] == ["claude"]:
        seen["input"] = kw.get("input", "")
        return subprocess.CompletedProcess(argv, 0, "x" * 500, "")
    return real_run(argv, **kw)
umem.subprocess.run = fake_run
dec = os.path.join(HOME, "LID", "codemix", "docs", "decisions.md")
cases = {
    "normal D1..D12": "### D1. a\n### D2. b\n### D12. c\n",
    "no D-numbers": "# Decisions\n### Use GPU 1 only\n### Keep contractions\n",
    "D10a after D11 (sub-decision appended last)": "### D10. a\n### D11. b\n### D10a. amendment to D10\n",
    "newest-first file (D12 at top)": "### D12. newest\n### D11. b\n### D1. oldest\n",
    "D-numbers with 3 digits then 2": "### D100. x\n### D99. y\n",
    "headings '## D7' and '###D8' (no space)": "### D5. ok\n## D7. level two\n###D8. no space\n",
    "decisions.md missing": None,
    "decisions.md not UTF-8": b"### D1. caf\xe9\n### D2. b\n",
}
for name, content in cases.items():
    fresh()
    if content is None:
        os.remove(dec)
    elif isinstance(content, bytes):
        open(dec, "wb").write(content)
    else:
        open(dec, "w").write(content)
    seen.clear()
    try:
        umem.summarise("[2026-10-29T10:00] USER: hi", lid(), "dec00001")
        m = re.search(r"continuing after (\S+)", seen["input"])
        print(f"{name:45} -> 'continuing after {m.group(1)}'")
    except Exception as e:
        print(f"{name:45} -> EXCEPTION {e!r:.90}")
# full handoff with the non-UTF-8 decisions file: what is left behind?
fresh(); open(dec, "wb").write(b"### D1. caf\xe9\n")
try:
    umem.handoff({"session_id": "dec00002", "transcript_path": REAL, "cwd": os.path.join(HOME, "LID")}, lid(), "test")
except Exception as e:
    print("handoff with latin-1 decisions.md:", repr(e)[:80])
print("  left behind: handoffs", len(glob.glob(os.path.join(auto_dir(), "AUTO_*.md"))), "raw", len(glob.glob(os.path.join(auto_dir(), "raw", "*"))))
fresh()
