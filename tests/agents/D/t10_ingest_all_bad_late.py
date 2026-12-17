"""ingest-all when a transcript's bad byte sits AFTER the first read chunk (cwd is found first, then archive() raises):
the whole run aborts with a traceback, later transcripts are not archived, and optimize/VACUUM never run."""
from _common import *
fresh_db()
pd = os.path.join(HOME, ".claude", "projects", umem.slug(LID)); os.makedirs(pd, exist_ok=True)
names = ["aaaa-good.jsonl", "mmmm-latebad.jsonl", "zzzz-good.jsonl"]
write_jsonl(os.path.join(pd, names[0]), [user("first good session")])
good = "".join(json.dumps(user("padding prompt number %d " % i + "x" * 200)) + "\n" for i in range(400)).encode()   # ~100 kB
open(os.path.join(pd, names[1]), "wb").write(good + b'{"type":"user","cwd":"x","message":{"content":"caf\xe9"}}\n')
write_jsonl(os.path.join(pd, names[2]), [user("last good session zzzzmarker")])
rc, out, err = cli("ingest-all")
print("ingest-all rc", rc, "\n  stdout:", out.strip().replace("\n", "\n          "), "\n  stderr last:", err.strip().splitlines()[-1:])
rc2, out2, _ = cli("search", "zzzzmarker")
check("ingest-all does not abort on one bad transcript", rc == 0 and "zzzz-goo" in out2, f"rc={rc}; zzzz archived: {'zzzz-goo' in out2}")
for n in names:
    os.remove(os.path.join(pd, n))
done()
