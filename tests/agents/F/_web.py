"""Shared helpers for agent F web tests. Run tests only via:  python3 $S/harness.py py F $S/tests/F/<test>.py"""
import http.client, json, os, signal, subprocess, sys, time

S = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HARNESS = os.path.join(S, "harness.py")
BOX = os.path.join(S, "agents", "F")
HOME = os.path.join(BOX, "home")
DB = os.path.join(HOME, ".claude", "unified_memory", "conversations.db")
TESTDIR = os.path.dirname(os.path.abspath(__file__))
assert os.environ.get("HOME") == HOME, "run through: harness.py py F <file>"


def start(port):
    """Start the sandbox server through the harness; returns its pid once the port answers."""
    # the harness must see the user's login HOME to pass its own isolation check; it then forces HOME=sandbox for the server
    import pwd
    env = dict(os.environ, HOME=pwd.getpwuid(os.getuid()).pw_dir)
    p = subprocess.run([sys.executable, HARNESS, "web", "F", str(port)], capture_output=True, text=True, env=env)
    out = p.stdout.strip()
    if not out:
        raise SystemExit("harness web failed: " + p.stderr)
    pid = int(out.split()[-1])
    for _ in range(100):
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            c.request("GET", "/nonexistent")
            c.getresponse().read()
            return pid
        except OSError:
            time.sleep(0.05)
    raise SystemExit(f"server on {port} did not start; see {BOX}/web.log")


def stop(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


def req(port, path, method="GET", headers=None, body=None, timeout=120):
    t = time.perf_counter()
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    c.putrequest(method, path, skip_host=bool(headers and "Host" in headers), skip_accept_encoding=True)
    for k, v in (headers or {}).items():
        c.putheader(k, v)
    if body is not None:
        c.putheader("Content-Length", str(len(body)))
    c.endheaders(body.encode() if isinstance(body, str) else body)
    r = c.getresponse()
    b = r.read()
    return r.status, dict(r.getheaders()), b, (time.perf_counter() - t) * 1000


def show(label, port, path, **kw):
    st, h, b, ms = req(port, path, **kw)
    txt = b[:160].decode("utf-8", "replace").replace("\n", "\\n")
    print(f"{label:<44} {kw.get('method', 'GET'):<7} {path[:60]:<60} -> {st} {ms:7.1f} ms  ctype={h.get('Content-Type', '-')!s:<32} body={txt!r}")
    return st, h, b, ms
