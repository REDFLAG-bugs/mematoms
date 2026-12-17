"""Early handoff ('++' prompt) runs handoff() inside the UserPromptSubmit hook, whose timeout in settings.json is 10 s,
while summarise() allows claude -p 480 s. Stub claude sleeps 25 s (a real claude -p summary takes about a minute).
DRIVER: run with plain `python3 t12_early_handoff_10s_timeout.py` — it only calls `harness.py hook C prompt` and
`harness.py py C t12_inspect.py`; it never imports umem. We emulate Claude Code's 10 s timeout two ways on processes
this driver starts: A) kill the whole process group, B) kill only the top process (the hook python survives)."""
import json, os, signal, subprocess, sys, time
S = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
H, HOME = os.path.join(S, "harness.py"), os.path.join(S, "agents", "C", "home")
AUTO = os.path.join(HOME, "LID", "codemix", "docs", "handoffs_auto")
LOG = os.path.join(HOME, ".claude", "unified_memory", "hook.log")

def state():
    md = [f for f in os.listdir(AUTO) if f.startswith("AUTO_") and "early001" in f] if os.path.isdir(AUTO) else []
    raw = [f for f in os.listdir(os.path.join(AUTO, "raw")) if "early001" in f] if os.path.isdir(os.path.join(AUTO, "raw")) else []
    return len(md), len(raw)

for mode in ("A kill group", "B kill top only"):
    subprocess.run(f"rm -f {AUTO}/*early001* {AUTO}/raw/*early001*", shell=True)
    data = json.dumps({"session_id": "early001-x", "prompt": "++ re-run the eval on GPU 0 and report RTF",
                       "transcript_path": os.path.join(S, "fixtures", "real_session.jsonl"), "cwd": os.path.join(HOME, "LID")})
    env = dict(os.environ, CLAUDE_STUB="slow", CLAUDE_STUB_SLEEP="25")
    p = subprocess.Popen([sys.executable, H, "hook", "C", "prompt", data], env=env, start_new_session=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = p.communicate(timeout=10); print("finished inside 10 s:", out[:200], err[:200])
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGTERM) if mode.startswith("A") else p.terminate()
        p.wait()
    at10 = state()
    time.sleep(22)
    log = [l[20:120] for l in open(LOG).read().splitlines() if "early001" in l] if os.path.exists(LOG) else []
    print(f"{mode}: at the 10 s kill (handoff .md, raw .xz) = {at10}; 32 s later = {state()}\n   hook.log: {log[-2:]}")
