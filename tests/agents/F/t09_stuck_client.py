"""F-09: the response is written while the global lock is held. A client that asks for a big response and does not read it
(stalled tab, suspended process, any local program) freezes the whole server. Also: harness/port-busy start, very long query.
Run: python3 $S/harness.py py F $S/tests/F/t09_stuck_client.py"""
import json, os, socket, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, req, show, HOME, BOX
import umem

PORT = 8808
tp = os.path.join(os.path.dirname(HOME), "work", "big.jsonl")
with open(tp, "w") as fh:
    for i in range(4000):
        fh.write(json.dumps({"type": "user", "timestamp": "2026-10-29T07:00:00Z", "message": {"content": f"m{i} " + "lorem ipsum " * 250}}) + "\n")
PROJ = {"_root": os.path.join(HOME, "LID"), "name": "LID code-switch ASR"}
umem.archive(tp, "t09-big-session", PROJ, PROJ["_root"])
pid = start(PORT)
try:
    st, h, b, ms = req(PORT, "/api/session?id=t09-big-session&count=100000000")
    print(f"whole big session in one response: {len(b) / 1e6:.1f} MB in {ms:.0f} ms")
    s = socket.create_connection(("127.0.0.1", PORT))
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    s.sendall(b"GET /api/session?id=t09-big-session&count=100000000 HTTP/1.0\r\nHost: x\r\n\r\n")
    time.sleep(1.5)            # never read the answer
    for path in ("/", "/api/graph"):
        try:
            st, h, b, ms = req(PORT, path, timeout=8)
            print(f"while a client is not reading: GET {path} -> {st} in {ms:.0f} ms")
        except socket.timeout:
            print(f"while a client is not reading: GET {path} -> no answer within 8 s (server frozen)")
    s.close()
    time.sleep(0.5)
    show("after the stuck client disconnects", PORT, "/")
    q = "%20OR%20".join(f"term{i}" for i in range(6000))
    show("very long FTS query (6000 OR terms)", PORT, "/api/search?q=" + q)
    # starting a second server on a port that is already in use
    import pwd
    env = dict(os.environ, HOME=pwd.getpwuid(os.getuid()).pw_dir)
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(BOX), "..", "harness.py"), "web", "F", str(PORT)],
                         capture_output=True, text=True, env=env).stdout.strip()
    time.sleep(1)
    pid2 = int(out)
    alive = umem.pid_alive(pid2)
    print(f"second 'harness web F {PORT}' printed pid {pid2}; alive after 1 s: {alive}; web.log tail: "
          f"{open(os.path.join(BOX, 'web.log')).read().strip().splitlines()[-1:]}")
finally:
    stop(pid)
    umem.archive(os.devnull, "t09-big-session", PROJ, PROJ["_root"])
    os.remove(tp)
