"""G5: each documented environment switch, checked against its documented effect.
UMEM_NEW_SESSION / UMEM_KILL = 1 are tested IN-PROCESS with open_terminal, claude_pid and subprocess.Popen replaced by recorders
(nothing is opened or killed; claude_pid would otherwise find the REAL claude process running this test)."""
import glob, json, os, sqlite3
from common import run, hook_input, BASE, LID, SANDBOX

dbp = os.path.join(BASE, "conversations.db")
auto_dir = os.path.join(LID, "codemix", "docs", "handoffs_auto")
n_handoffs = lambda: len(glob.glob(os.path.join(auto_dir, "AUTO_HANDOFF_*.md")))
stub_calls = lambda: open(os.path.join(SANDBOX, "stub_calls.log")).read().count("\n")


def live_rows():
    c = sqlite3.connect(dbp)
    n = c.execute("SELECT count(*) FROM live").fetchone()[0]
    c.close()
    return n


res = {}
# UMEM_OFF=1: every event silent, no DB writes, no handoff
b_live, b_h = live_rows(), n_handoffs()
outs = [run(ev, hook_input("x", sid="g-off-1", prompt="++ go", trigger="auto", tool_input={"file_path": "/tmp/a"}), env={"UMEM_OFF": "1"})
        for ev in ("session-start", "prompt", "precompact", "session-end", "pre-tool", "post-tool")]
res["UMEM_OFF=1"] = all(not o["out"] and o["rc"] == 0 for o in outs) and live_rows() == b_live and n_handoffs() == b_h
# UMEM_OFF does not affect the CLI (documented as hook switch) - informative
res["UMEM_OFF=1 leaves CLI working"] = "sessions" in run("stats", None, raw="", env={"UMEM_OFF": "1"})["out"]

# UMEM_EARLY_HANDOFF=0 with ++ -> no handoff, grounding printed
b_h, b_s = n_handoffs(), stub_calls()
o = run("prompt", hook_input("x", sid="g-eh0", prompt="++ please do it"), env={"UMEM_EARLY_HANDOFF": "0"})
res["UMEM_EARLY_HANDOFF=0"] = n_handoffs() == b_h and stub_calls() == b_s and "Grounding" in o["out"]
# default (=1) with ++ -> handoff written
o = run("prompt", hook_input("x", sid="g-eh1", prompt="++ please do it"), env={"CLAUDE_STUB": "ok"})
res["UMEM_EARLY_HANDOFF default, ++ makes a handoff"] = n_handoffs() == b_h + 1

# UMEM_WINDOW
o = run("prompt", hook_input("x", sid="g-win", prompt="hi"), env={"UMEM_WINDOW": "1000000", "UMEM_EARLY_HANDOFF": "0"})
o2 = run("prompt", hook_input("x", sid="g-win", prompt="hi"), env={"UMEM_WINDOW": "200000", "UMEM_EARLY_HANDOFF": "0"})
meter = lambda s: json.loads(s)["hookSpecificOutput"]["additionalContext"].split("Context ")[1].split(")")[0] + ")"
print("UMEM_WINDOW=1000000:", meter(o["out"]), "| UMEM_WINDOW=200000:", meter(o2["out"]))
res["UMEM_WINDOW"] = "/ 1000k" in o["out"] and "/ 200k" in o2["out"]
o3 = run("prompt", hook_input("x", sid="g-win", prompt="hi"), env={"UMEM_WINDOW": "200k"})
res["UMEM_WINDOW=200k (bad value) keeps grounding"] = "Grounding" in o3["out"]

# UMEM_PROMPT_GUARD=0
o = run("prompt", hook_input("x", sid="g-pg", prompt="hi"), env={"UMEM_PROMPT_GUARD": "0"})
res["UMEM_PROMPT_GUARD=0 suppresses grounding"] = o["out"] == ""
# ...but it also hides the 'handoff written but no window opened' note (the only notice the user would get)
o = run("prompt", hook_input("x", sid="g-pg2", prompt="++ please do it"), env={"UMEM_PROMPT_GUARD": "0", "CLAUDE_STUB": "ok"})
res["UMEM_PROMPT_GUARD=0 still reports a written handoff"] = "handoff" in o["out"].lower()

# UMEM_DRYRUN=1 on precompact
b_s = open(os.path.join(SANDBOX, "stub_calls.log")).read()
o = run("precompact", hook_input("PreCompact", sid="g-dry", trigger="auto"), env={"UMEM_DRYRUN": "1", "CLAUDE_STUB": "ok"})
res["UMEM_DRYRUN=1 precompact"] = "[dry run]" in o["out"]
print("DRYRUN precompact stdout:", o["out"][:200])

# UMEM_MANUAL
o = run("precompact", hook_input("PreCompact", sid="g-man0", trigger="manual"), env={"UMEM_DRYRUN": "1"})
o1 = run("precompact", hook_input("PreCompact", sid="g-man1", trigger="manual"), env={"UMEM_DRYRUN": "1", "UMEM_MANUAL": "1"})
res["UMEM_MANUAL unset ignores manual /compact"] = o["out"] == ""
res["UMEM_MANUAL=1 handles manual /compact (when the hook is called)"] = "[dry run]" in o1["out"]
settings = json.load(open("/Users/example/.claude/settings.json"))  # read-only
m = [g.get("matcher") for g in settings["hooks"].get("PreCompact", [])]
print(f"real settings.json PreCompact matchers: {m} -> Claude Code only calls the hook for trigger 'auto'; UMEM_MANUAL=1 can never fire")
res["UMEM_MANUAL reachable with real settings"] = any(x in (None, "", "manual", "*") or "manual" in (x or "") for x in m)

# UMEM_NEW_SESSION / UMEM_KILL in-process with recorders
import umem
calls = []
umem.open_terminal = lambda root, text: calls.append(("open_terminal", root)) or 0
umem.claude_pid = lambda: 424242
real_popen = umem.subprocess.Popen
umem.subprocess.Popen = lambda *a, **k: calls.append(("Popen", a[0])) or None
umem.summarise = lambda text, proj, sid, request=None: ("stub body " * 60, "test")
proj = umem.project(LID)
data = hook_input("x", sid="g-ns-kill-0001")
for ns, kill in (("1", "1"), ("1", "0"), ("0", "1")):
    calls.clear()
    os.environ.update(UMEM_NEW_SESSION=ns, UMEM_KILL=kill)
    os.environ.pop("UMEM_DRYRUN", None)
    path, opened = umem.handoff(data, proj, "test")
    print(f"UMEM_NEW_SESSION={ns} UMEM_KILL={kill}: opened={opened}, actions={calls}")
    res[f"NEW_SESSION={ns} KILL={kill}"] = (bool([c for c in calls if c[0] == 'open_terminal']) == (ns == "1") and
                                            bool([c for c in calls if c[0] == 'Popen']) == (ns == "1" and kill == "1"))
umem.subprocess.Popen = real_popen
os.environ.update(UMEM_NEW_SESSION="0", UMEM_KILL="0")

print()
for k, v in res.items():
    print(f"{'PASS' if v else 'FAIL'}  {k}")
