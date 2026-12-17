"""Shared helpers for agent B tests. Run tests only via: python3 harness.py py B tests/B/<test>.py"""
import contextlib, io, json, os, sys, uuid
import umem

H = os.environ["HOME"]
SB = os.environ["UMEM_SANDBOX"]
TDIR = os.path.join(H, ".claude", "projects", "-B-tests")
LID = os.path.join(H, "LID")
os.makedirs(TDIR, exist_ok=True)
FIX = os.path.join(os.path.dirname(SB.rstrip("/")), "..", "fixtures")
FIX = os.path.realpath(os.path.join(SB, "..", "..", "fixtures"))


def asst(tokens, model="claude-opus-5-5", side=False, usage=None, text="ok"):
    u = usage if usage is not None else {"input_tokens": 2, "cache_creation_input_tokens": 0,
                                         "cache_read_input_tokens": tokens - 2 - 10, "output_tokens": 10}
    r = {"type": "assistant", "timestamp": "2026-10-29T01:00:00",
         "message": {"role": "assistant", "content": [{"type": "text", "text": text}], "usage": u}}
    if model is not None:
        r["message"]["model"] = model
    if side:
        r["isSidechain"] = True
    return r


def user(text):
    return {"type": "user", "timestamp": "2026-10-29T01:00:00", "message": {"role": "user", "content": text}}


def transcript(records, name=None, raw_tail=""):
    p = os.path.join(TDIR, (name or uuid.uuid4().hex) + ".jsonl")
    with open(p, "w") as fh:
        for r in records:
            fh.write((r if isinstance(r, str) else json.dumps(r)) + "\n")
        fh.write(raw_tail)
    return p


def run_prompt(text, tpath, sid=None, cwd=LID, env=None):
    """Call umem.prompt in-process; return (stdout text, parsed json or None)."""
    old = {}
    for k, v in (env or {}).items():
        old[k] = os.environ.get(k)
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    data = {"session_id": sid or uuid.uuid4().hex, "transcript_path": tpath, "cwd": cwd, "prompt": text,
            "hook_event_name": "UserPromptSubmit"}
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try:
                umem.prompt(data, umem.project(cwd))
            except Exception as e:  # mimic main(): error is swallowed
                print(f"<<EXCEPTION {e!r}>>")
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    out = buf.getvalue().strip()
    try:
        j = json.loads(out.splitlines()[-1]) if out else None
    except ValueError:
        j = None
    return out, j


def ctx_line(j):
    if not j:
        return None
    return (j.get("hookSpecificOutput") or {}).get("additionalContext", "").split("\n")[0][-30:]


def auto_dir():
    return umem.project(LID)["auto_dir"]


def list_auto():
    d = auto_dir()
    a = sorted(f for f in os.listdir(d) if f.startswith("AUTO_HANDOFF")) if os.path.isdir(d) else []
    r = sorted(os.listdir(os.path.join(d, "raw"))) if os.path.isdir(os.path.join(d, "raw")) else []
    return a, r


def check(label, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {label}" + (f" :: {detail}" if detail else ""))
    return cond
