"""10 MB single message; non-UTF-8 bytes; a lone UTF-16 surrogate escape; a non-object JSON line; and what ingest-all
does when ONE transcript among several is bad."""
import random, string
from _common import *
fresh_db()
P = proj()
random.seed(1)
words = ["".join(random.choice(string.ascii_lowercase) for _ in range(random.randint(3, 9))) for _ in range(5000)]
big = " ".join(random.choice(words) for _ in range(1_700_000))[:10_000_000] + " needleword"
tr = write_jsonl(os.path.join(WORK, "big.jsonl"), [user("short question"), asst(big)])
t = time.time(); r = umem.archive(tr, "bigmsg", P, LID); dt = time.time() - t
print(f"10 MB message: archive {r} in {dt:.1f}s; db {os.path.getsize(DB)/1e6:.1f} MB")
check("10 MB message archives in under 5 s (prompt hook budget)", dt < 5, f"{dt:.1f}s")
t = time.time(); rc, out, err = cli("search", "needleword"); dt2 = time.time() - t
print(f"search needleword: rc={rc} {dt2:.1f}s -> {out.strip()[:120]}")
check("search finds a word at the end of a 10 MB message", "needleword" in out)
t = time.time(); rc, out, err = cli("show", "bigmsg"); print(f"show bigmsg: {len(out)/1e6:.1f} MB printed in {time.time()-t:.1f}s (no truncation)")

def bad(name, raw):
    p = os.path.join(WORK, name); open(p, "wb").write(raw); return p
good_line = (json.dumps(user("valid prompt before the bad byte"), ensure_ascii=False) + "\n").encode()
cases = {
  "latin1": good_line + b'{"type":"user","cwd":"%s","timestamp":"2026-10-29T10:00:00Z","message":{"content":"caf\xe9 latin-1 byte"}}\n' % LID.encode(),
  "surrogate": good_line + b'{"type":"user","cwd":"%s","timestamp":"2026-10-29T10:00:00Z","message":{"content":"half emoji \\ud83d here"}}\n' % LID.encode(),
  "nonobject": good_line + b'[1,2,3]\n',
  "truncated": good_line + b'{"type":"user","cwd":"x","message":{"content":"cut off mid-wri',
}
for name, raw in cases.items():
    p = bad(name + ".jsonl", raw)
    try:
        r = umem.archive(p, name, P, LID); res = f"ok {r}"
    except Exception as e:
        res = f"RAISES {type(e).__name__}: {str(e)[:70]}"
    print(f"  archive({name:9}) -> {res}")
    check(f"archive tolerates a '{name}' line (keeps the good messages)", res.startswith("ok") and r[0] >= 1)

# the prompt hook on the latin-1 transcript: error is swallowed, so the session is silently never archived
data = {"session_id": "latin1hook", "transcript_path": os.path.join(WORK, "latin1.jsonl"), "cwd": LID, "prompt": "x"}
n0 = len(hooklog_tail(10**6)); rc, out, err, dt = hook("prompt", data)
print("prompt hook rc", rc, "log:", hooklog_tail(10**6)[n0:])
check("prompt hook does not raise into the session", rc == 0 and "Traceback" not in err)

# ingest-all with one bad transcript among good ones
pd = os.path.join(HOME, ".claude", "projects", umem.slug(LID)); os.makedirs(pd, exist_ok=True)
names = ["aaaa-good.jsonl", "mmmm-bad.jsonl", "zzzz-good.jsonl"]
write_jsonl(os.path.join(pd, names[0]), [user("first good session")])
open(os.path.join(pd, names[1]), "wb").write(cases["latin1"])
write_jsonl(os.path.join(pd, names[2]), [user("last good session zzzzmarker")])
fresh_db()
rc, out, err = cli("ingest-all")
print("ingest-all rc", rc, "\n  stdout:", out.strip().replace("\n", "\n          "), "\n  stderr last:", err.strip().splitlines()[-1:])
rc2, out2, _ = cli("search", "zzzzmarker")
check("ingest-all skips a bad transcript and still archives the rest", rc == 0 and "zzzz-goo" in out2, out2.strip()[:60])
for n in names:
    os.remove(os.path.join(pd, n))
done()
