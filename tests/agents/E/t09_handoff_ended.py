"""E13: the ended flag when an early handoff ends the session (opened == 0, UMEM_KILL on).
Nothing real is opened or killed: open_terminal and subprocess.Popen are replaced in-process, claude_pid returns our sleep."""
from ecommon import *

fresh("t09")
X = proj_dir("X")
calls = []
try:
    old = sleeper()
    umem.open_terminal = lambda root, text: (calls.append(("open_terminal", text[:60])), 0)[1]
    import types  # replace Popen only as seen from umem (real subprocess.run still used for git / stub claude)
    umem.subprocess = types.SimpleNamespace(run=subprocess.run, DEVNULL=subprocess.DEVNULL,
                                            Popen=lambda *a, **k: calls.append(("Popen", a[0][-1])))
    os.environ["UMEM_NEW_SESSION"] = "1"; os.environ["UMEM_KILL"] = "1"
    out = prompt("hhhhhhhh-hand", X, "++ continue the eval in a fresh window", old)
    show("hook output", out.strip())
    show("calls (faked)", calls)
    show("row after handoff", q("SELECT pid, ended IS NOT NULL, task FROM live WHERE session_id='hhhhhhhh-hand'"))
    show("listed to others after handoff", "hhhhhhhh" in ctx(prompt("bbbbbbbb", X, "hi", sleeper())))
    # within the 6 s before the kill, the user types again in the old window -> ended is cleared
    os.environ["UMEM_EARLY_HANDOFF"] = "0"
    prompt("hhhhhhhh-hand", X, "wait, one more thing", old)
    show("row after one more prompt in the dying window", q("SELECT ended FROM live WHERE session_id='hhhhhhhh-hand'"))
    # opened != 0 (no terminal): session stays, not ended (correct)
    umem.open_terminal = lambda root, text: None
    os.environ["UMEM_EARLY_HANDOFF"] = "1"
    out = prompt("kkkkkkkk-keep", X, "++ try handoff without a terminal", sleeper())
    show("no-terminal case row", q("SELECT ended FROM live WHERE session_id='kkkkkkkk-keep'"))
finally:
    cleanup()
