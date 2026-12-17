"""G3: wall-clock time of every hook event (subprocess, like Claude Code runs it) on the 7 MB fixture transcript and on a
synthetic ~50 MB transcript (fixture repeated 7x). Compares with the settings.json timeouts. Also an in-process breakdown of
the prompt hook (archive vs the rest)."""
import json, os, statistics, time
from common import run, hook_input, FIXTURE, WORK

TIMEOUTS = {"session-start": 20, "prompt": 10, "precompact": 600, "session-end": 15, "pre-tool": 10, "post-tool": 10}
big = os.path.join(WORK, "big_session.jsonl")
if not os.path.exists(big):
    data = open(FIXTURE, "rb").read()
    with open(big, "wb") as fh:
        for _ in range(7):
            fh.write(data)
print(f"fixture {os.path.getsize(FIXTURE) / 1e6:.1f} MB; synthetic {os.path.getsize(big) / 1e6:.1f} MB")


def timed(ev, tr, sid, n=3, **kw):
    ms = []
    for _ in range(n):
        r = run(ev, hook_input("x", sid=sid, transcript=tr, prompt="short question about the WER numbers",
                               tool_input={"file_path": "/tmp/g_latency.txt"}, trigger="auto", **kw),
                env={"UMEM_DRYRUN": "1", "CLAUDE_STUB": "ok", "UMEM_EARLY_HANDOFF": "0"}, timeout=900)
        assert r["rc"] == 0, r
        ms.append(r["ms"])
    return ms


for label, tr, sid in (("7 MB", FIXTURE, "g-lat-7mb"), ("50 MB", big, "g-lat-50mb")):
    for ev in ("session-start", "prompt", "pre-tool", "post-tool", "session-end", "precompact"):
        n = 1 if ev == "precompact" else 3
        ms = timed(ev, tr, sid, n=n)
        med = statistics.median(ms)
        flag = "OVER TIMEOUT" if med / 1000 > TIMEOUTS[ev] else ("> 50% of timeout" if med / 1000 > TIMEOUTS[ev] / 2 else "ok")
        print(f"{label:6s} {ev:14s} median {med:8.0f} ms  (runs: {', '.join(f'{m:.0f}' for m in ms)})  timeout {TIMEOUTS[ev]} s  {flag}")

# in-process breakdown of one prompt hook on each transcript
import umem
for label, tr in (("7 MB", FIXTURE), ("50 MB", big)):
    proj = umem.project(umem.os.path.join(os.environ["HOME"], "LID"))
    t = time.time(); msgs = umem.messages(tr); t_parse = time.time() - t
    t = time.time(); umem.archive(tr, "g-breakdown-" + label, proj, ""); t_arch = time.time() - t
    t = time.time(); umem.context_usage(tr); t_usage = time.time() - t
    print(f"{label}: messages() {t_parse * 1000:.0f} ms ({len(msgs)} msgs); archive() total {t_arch * 1000:.0f} ms; context_usage {t_usage * 1000:.0f} ms")
