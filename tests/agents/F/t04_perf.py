"""F-04: /api/graph time + server memory with many sessions; the global lock blocking other requests during a rebuild;
rebuild after a single live-table write; search and long-session paging times.
The sandbox DB is moved aside and restored at the end.  Usage: harness.py py F t04_perf.py [N=200] [msgs_max=1500]"""
import json, os, random, shutil, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, req, DB, HOME
import umem

N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
MAXM = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
PORT = 8804
rnd = random.Random(7)
VOCAB = [f"w{i:04d}x" for i in range(6000)]
TOPICS = [rnd.sample(VOCAB, 300) for _ in range(25)]
work = os.path.join(os.path.dirname(HOME), "work", "synth")
os.makedirs(work, exist_ok=True)


def rss_mb(pid):
    return int(subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip() or 0) / 1024


def make(n):
    t = time.time()
    for k in range(n):
        topic = TOPICS[k % 25]
        nm = MAXM if k == 0 else rnd.randint(20, MAXM)
        p = os.path.join(work, f"s{k}.jsonl")
        with open(p, "w") as fh:
            for i in range(nm):
                words = [rnd.choice(topic) if rnd.random() < .5 else rnd.choice(VOCAB) for _ in range(rnd.randint(20, 90))]
                ts = f"2026-{1 + k % 9:02d}-{1 + k % 27:02d}T{i // 3600 % 24:02d}:{i // 60 % 60:02d}:{i % 60:02d}Z"
                fh.write(json.dumps({"type": "user" if i % 2 == 0 else "assistant", "timestamp": ts,
                                     "message": {"content": " ".join(words)} if i % 2 == 0 else
                                     {"content": [{"type": "text", "text": " ".join(words)}]}}) + "\n")
        proj = {"_root": f"/synthetic/proj{k % 12}", "name": f"proj{k % 12}"}
        umem.archive(p, f"synth-{k:04d}", proj, proj["_root"])
        os.remove(p)
    c = umem.db()
    with c:
        for k in range(n):
            for f in rnd.sample(range(40), 3):
                c.execute("INSERT INTO touches VALUES (?,?,?)", (f"synth-{k:04d}", f"/synthetic/file{f}.py", "2026-10-01 00:00:00"))
    c.close()
    print(f"built {n} synthetic sessions in {time.time() - t:.1f} s; db {os.path.getsize(DB) / 1e6:.1f} MB")


bak = DB + ".t04bak"
shutil.move(DB, bak)
pid = None
try:
    make(N)
    c = umem.db()
    print("sessions/messages/text MB:", c.execute("SELECT count(*), sum(n_msgs), round(sum(text_bytes)/1e6,1) FROM sessions").fetchone())
    c.close()
    pid = start(PORT)
    print(f"server rss at start: {rss_mb(pid):.0f} MB")
    # cold build, while another thread asks for the page itself
    page = {}

    def get_page():
        time.sleep(0.2)
        page["r"] = req(PORT, "/")
    th = threading.Thread(target=get_page)
    th.start()
    st, h, b, ms = req(PORT, "/api/graph")
    th.join()
    g = json.loads(b)
    kinds = {}
    for l in g["links"]:
        kinds[l["kind"]] = kinds.get(l["kind"], 0) + 1
    print(f"/api/graph cold: {st} {ms:.0f} ms, {len(b) / 1e6:.2f} MB JSON, {len(g['nodes'])} nodes, links {kinds}; rss now {rss_mb(pid):.0f} MB")
    print(f"GET / sent 0.2 s after the graph request waited: {page['r'][3]:.0f} ms (static page, blocked by the global lock)")
    st, h, b, ms = req(PORT, "/api/graph")
    print(f"/api/graph warm (cached): {ms:.1f} ms")
    c = umem.db()
    with c:   # what the prompt hook does on every user prompt of a live session
        c.execute("INSERT OR REPLACE INTO live VALUES ('live-x','/synthetic/proj0','proj0','/synthetic/proj0',?, '2026-10-29 00:00:00',"
                  "?, 'typing', NULL)", (os.getpid(), time.strftime("%F %T")))
    c.close()
    st, h, b, ms = req(PORT, "/api/graph")
    print(f"/api/graph after ONE live-table write (cache invalidated): {ms:.0f} ms; rss {rss_mb(pid):.0f} MB")
    for q in ("w0001x", "w0001x OR w0002x OR w0003x", "w00*"):
        st, h, b, ms = req(PORT, "/api/search?q=" + q.replace(" ", "%20"))
        print(f"/api/search q={q!r}: {ms:.0f} ms, {len(json.loads(b)['hits'])} hits")
    for start_ in (0, MAXM - 60):
        st, h, b, ms = req(PORT, f"/api/session?id=synth-0000&start={start_}&count=60")
        print(f"/api/session {MAXM}-msg session start={start_}: {ms:.0f} ms, {len(b) / 1e3:.0f} kB")
    st, h, b, ms = req(PORT, "/api/session?id=synth-0000&count=100000000")
    print(f"/api/session whole {MAXM}-msg session in one call (count=1e8): {ms:.0f} ms, {len(b) / 1e6:.2f} MB")
    print(f"server rss at end: {rss_mb(pid):.0f} MB")
finally:
    if pid:
        stop(pid)
    os.remove(DB)
    shutil.move(bak, DB)
    print("original sandbox DB restored")
