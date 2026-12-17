"""DB size: 50 re-archives of the real fixture (same file), then 50 re-archives of a growing transcript (what the prompt
hook does on every prompt), then ingest-all (fts optimize + VACUUM). Also the compression ratio."""
from _common import *
def size():
    c = sqlite3.connect(DB)
    pc, fl, ps = (c.execute(f"PRAGMA {p}").fetchone()[0] for p in ("page_count", "freelist_count", "page_size"))
    fts = c.execute("SELECT count(*), sum(length(block)) FROM fts_data").fetchone()
    return f"file {os.path.getsize(DB)/1e3:7.1f} kB  free pages {fl:4d}/{pc}  fts_data rows {fts[0]} ({(fts[1] or 0)/1e3:.1f} kB)"
fresh_db()
P = proj()
fsz = os.path.getsize(FIX)
t = time.time(); m, tb, sb = umem.archive(FIX, "fixture", P, LID); dt = time.time() - t
print(f"fixture {fsz/1e6:.2f} MB transcript -> {m} messages, {tb/1e3:.1f} kB text -> {sb/1e3:.1f} kB LZMA (ratio {tb/sb:.2f}x; "
      f"{fsz/sb:.0f}x smaller than the transcript); archive took {dt*1000:.0f} ms")
s1 = os.path.getsize(DB); print("after 1 archive :", size())
t = time.time()
for i in range(50):
    umem.archive(FIX, "fixture", P, LID)
print(f"after 50 more   : {size()}   ({(time.time()-t)/50*1000:.0f} ms each)")
s50 = os.path.getsize(DB)
check("50 identical re-archives keep the DB under 2x its 1-archive size", s50 < 2 * s1, f"{s1/1e3:.0f} kB -> {s50/1e3:.0f} kB")

lines = open(FIX, encoding="utf-8").read().splitlines(True)
g = os.path.join(WORK, "growing.jsonl")
for k in range(1, 51):
    open(g, "w", encoding="utf-8").writelines(lines[: len(lines) * k // 50])
    umem.archive(g, "growing", P, LID)
print("after 50 growing:", size())
sg = os.path.getsize(DB)
# ingest-all: copy both into the sandbox projects dir so ingest-all rebuilds them
pd = os.path.join(HOME, ".claude", "projects", umem.slug(LID)); os.makedirs(pd, exist_ok=True)
shutil.copy(FIX, os.path.join(pd, "fixture.jsonl")); shutil.copy(g, os.path.join(pd, "growing.jsonl"))
rc, out, err = cli("ingest-all")
print(out.strip().splitlines()[-1]); print("after ingest-all:", size())
si = os.path.getsize(DB)
print(f"SIZES kB: one={s1/1e3:.0f} fifty={s50/1e3:.0f} growing={sg/1e3:.0f} after_ingest_all={si/1e3:.0f}")
rc, out, err = cli("stats"); print(out.strip())
for f in ("fixture.jsonl", "growing.jsonl"):
    os.remove(os.path.join(pd, f))
done()
