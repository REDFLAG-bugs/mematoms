"""Shared helpers for agent D tests (archive + search). Run tests via: python3 harness.py py D tests/D/<file>.py"""
import json, os, shutil, sqlite3, subprocess, sys, time
import umem

S = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIX = os.path.join(S, "fixtures", "real_session.jsonl")
HOME = os.environ["HOME"]
assert HOME.startswith(os.path.join(S, "agents", "D")), HOME          # never touch the real home
DB = umem.DB
UMEM = os.path.join(HOME, ".claude", "hooks", "umem", "umem.py")
LID = os.path.join(HOME, "LID")
WORK = os.path.join(S, "agents", "D", "work", "t")
os.makedirs(WORK, exist_ok=True)


def fresh_db():
    for suf in ("", "-journal", "-wal", "-shm"):
        try:
            os.remove(DB + suf)
        except FileNotFoundError:
            pass


def proj():
    return umem.project(LID)


def counts(sid=None):
    c = sqlite3.connect(DB)
    w = " WHERE session_id=?" if sid else ""
    a = (sid,) if sid else ()
    r = dict(sessions=c.execute("SELECT count(*) FROM sessions" + w, a).fetchone()[0],
             convo=c.execute("SELECT count(*) FROM convo" + w, a).fetchone()[0],
             idx=c.execute("SELECT count(*) FROM idx" + w, a).fetchone()[0],
             fts_docs=c.execute("SELECT count(*) FROM fts_docsize").fetchone()[0])
    c.close()
    return r


def cli(*args, timeout=600):
    """Run the CLI as a separate process (same env as the harness gives us)."""
    p = subprocess.run([sys.executable, UMEM, *args], capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def hook(event, data, timeout=600):
    t = time.time()
    p = subprocess.run([sys.executable, UMEM, event], input=json.dumps(data), capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr, time.time() - t


def write_jsonl(path, records):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def user(text, ts="2026-10-29T10:00:00.000Z"):
    return {"type": "user", "timestamp": ts, "cwd": LID, "message": {"role": "user", "content": text}}


def asst(text, ts="2026-10-29T10:00:01.000Z"):
    return {"type": "assistant", "timestamp": ts, "cwd": LID, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def hooklog_tail(n=5):
    try:
        return open(os.path.join(umem.BASE, "hook.log")).read().splitlines()[-n:]
    except OSError:
        return []


RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(f"[{'PASS' if ok else 'BUG '}] {name}" + (f" -- {detail}" if detail else ""))


def done():
    bugs = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(bugs)} expectations held, {len(bugs)} bug(s) shown")
