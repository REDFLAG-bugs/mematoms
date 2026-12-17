"""session-start latency: end to end through the harness, and an in-process breakdown (project(), git, claude_pid(), register()).
Run: python3 $S/harness.py py A $S/tests/A/test_latency.py"""
import io, os, statistics, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _h import *  # noqa: F401,F403
import umem

N = 15
repo = os.path.join(PLAY, "repo")
if not os.path.isdir(os.path.join(repo, ".git")):
    os.makedirs(repo, exist_ok=True)
    subprocess.run(["git", "init", "-q", repo], check=True)
deep = os.path.join(repo, "src")
os.makedirs(deep, exist_ok=True)
plain = os.path.join(PLAY, "plain dir")
os.makedirs(plain, exist_ok=True)
cases = {"registered root (~/LID)": os.path.join(LID, "codemix"), "git repo subdir": deep, "plain non-git dir": plain}


def med(xs):
    return f"median {statistics.median(xs):6.1f} ms, max {max(xs):6.1f} ms"


def timed(f, n=N):
    xs = []
    for _ in range(n):
        t = time.perf_counter(); f(); xs.append((time.perf_counter() - t) * 1000)
    return xs


print("== end to end (harness.py hook A session-start ...), includes harness checks + 2 python start-ups")
empty = os.path.join(TESTS, "_empty.py")
open(empty, "w").write("")
base = timed(lambda: subprocess.run([sys.executable, HARNESS, "py", "A", empty], capture_output=True,
                                    env=dict(os.environ, HOME=__import__("pwd").getpwuid(os.getuid()).pw_dir)), 8)
print(f"  harness baseline (empty python file)  {med(base)}")
e2e = {k: [] for k in cases}
for i in range(N):          # interleaved so machine load (other agents) hits every case equally
    for label, cwd in cases.items():
        e2e[label].append(hook("session-start", {"session_id": f"lat-{i}", "cwd": cwd})[3])
base += timed(lambda: subprocess.run([sys.executable, HARNESS, "py", "A", empty], capture_output=True,
                                     env=dict(os.environ, HOME=__import__("pwd").getpwuid(os.getuid()).pw_dir)), 8)
os.remove(empty)
print(f"  harness baseline again (before+after)  {med(base)}")
for label, xs in e2e.items():
    print(f"  {label:36s}  {med(xs)}   => hook's own cost ~{statistics.median(xs) - statistics.median(base):.0f} ms")

print("\n== in-process breakdown (no interpreter start-up)")
t = time.perf_counter(); import importlib; importlib.reload(umem); print(f"  reload umem module: {(time.perf_counter() - t) * 1000:.1f} ms")
for label, cwd in cases.items():
    print(f"  project() {label:30s} {med(timed(lambda: umem.project(cwd)))}")
print(f"  git rev-parse alone                     {med(timed(lambda: subprocess.run(['git', '-C', deep, 'rev-parse', '--show-toplevel'], capture_output=True)))}")
print(f"  claude_pid() (ps walk up to 6 levels)   {med(timed(umem.claude_pid))}")
p = umem.project(os.path.join(LID, "codemix"))
cnt = iter(range(10**6))
print(f"  register() NEW session (ps walk runs)   {med(timed(lambda: umem.register({'session_id': f'lat-new-{next(cnt)}', 'cwd': LID}, p)))}")
print(f"  python start-up + import umem           {med(timed(lambda: subprocess.run([sys.executable, '-c', 'import umem'])))}")
print(f"  register() incl. claude_pid + sqlite    {med(timed(lambda: umem.register({'session_id': 'lat-reg', 'cwd': LID}, p)))}")


def ss():
    old = sys.stdout
    sys.stdout = io.StringIO()
    try:
        umem.session_start({"session_id": "lat-ss", "cwd": LID}, p)
    finally:
        sys.stdout = old


print(f"  session_start() whole (registered root) {med(timed(ss))}")
worst = max(statistics.median(x) for x in e2e.values()) - statistics.median(base)
check(f"hook's own session-start cost under 300 ms (worst case median ~{worst:.0f} ms)", worst < 300)
done()
