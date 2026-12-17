"""F-02: bind address (lsof), cross-origin reads (Origin header → CORS), DNS-rebinding (foreign Host header), security headers.
Optional read-only comparison with the user's real server:  ... t02_origin_host_bind.py --compare-8791  (GET only, prints headers only).
Run: python3 $S/harness.py py F $S/tests/F/t02_origin_host_bind.py"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import start, stop, req

PORT = 8802
pid = start(PORT)
try:
    ls = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-iTCP", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
    print("lsof LISTEN sockets of server pid", pid, ":\n" + ls)
    for label, hdr in (("no Origin", {}),
                       ("cross-origin Origin", {"Origin": "http://evil.example"}),
                       ("Origin null (sandboxed iframe / file://)", {"Origin": "null"}),
                       ("DNS-rebinding: Host evil.example", {"Host": f"evil.example:{PORT}"}),
                       ("rebinding + Origin same as Host", {"Host": f"evil.example:{PORT}", "Origin": f"http://evil.example:{PORT}"})):
        st, h, b, ms = req(PORT, "/api/graph", headers=hdr)
        cors = {k: v for k, v in h.items() if k.lower().startswith("access-control")}
        print(f"{label:<42} -> {st}, {len(b)} bytes, CORS headers: {cors or 'none'}")
    st, h, b, ms = req(PORT, "/api/session?id=x", method="OPTIONS", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    print(f"preflight OPTIONS -> {st} (a non-2xx preflight makes the browser refuse non-simple requests)")
    st, h, b, ms = req(PORT, "/")
    print("headers on / :", {k: v for k, v in h.items()})
    missing = [x for x in ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options") if x not in h]
    print("missing hardening headers on / :", missing)
    st, h, b, ms = req(PORT, "/api/graph")
    print("headers on /api/graph :", {k: v for k, v in h.items()})
    if "--compare-8791" in sys.argv:
        try:
            st, h, b, ms = req(8791, "/api/graph", headers={"Host": "evil.example:8791", "Origin": "http://evil.example:8791"})
        except OSError as e:
            print("REAL server 8791 not reachable:", e)
        else:
          print(f"REAL server 8791 (read-only GET) with foreign Host -> {st}, {len(b)} bytes, CORS: "
              f"{ {k: v for k, v in h.items() if k.lower().startswith('access-control')} or 'none'}")
finally:
    stop(pid)
