"""summarise(): stub fail / empty / ok-but-short; fallback content quality on the real transcript and on a
multi-paragraph synthetic one; does the fallback keep the carried request, decisions draft, numbers?"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
fresh()
p = lid()
text = umem.conversation(REAL)
for stub in ("fail", "empty", "ok"):
    os.environ["CLAUDE_STUB"] = stub
    open(os.path.join(BASE, "hook.log"), "w").close()
    body, method = umem.summarise(text, p, "sum00001", request="re-run eval on GPU 0")
    print(f"stub={stub:5} method={method!r:30} body={len(body)} chars; hook.log: {hooklog().strip()[20:140]!r}")

os.environ["CLAUDE_STUB"] = "fail"
body, _ = umem.summarise(text, p, "sum00001")
users = [l for l in body.splitlines() if l.startswith("- [")]
print("\n--- fallback on real transcript:", len(body), "chars,", len(users), "user bullets")
print(body[:700])

# multi-paragraph messages: what survives?
para_user = "Run the eval now.\n\nConstraints:\n- GPU 0 only\n- report RTF\n\nAlso check WER is below 0.40."
para_asst = "Done.\n\nResults:\nWER 0.379, RTF 0.021 (from /home/gpu-host/eval/run4.log).\n\nCheckpoint at /ckpt/v4.nemo."
t = write_transcript(tmp("para.jsonl"), [user(para_user), asst(para_asst)])
body, _ = umem.summarise(umem.conversation(t), p, "sum00002")
print("\n--- fallback for one multi-paragraph exchange:\n" + body)
for needle in ("GPU 0 only", "below 0.40", "0.379", "/ckpt/v4.nemo"):
    check(f"fallback keeps {needle!r}", needle in body)
