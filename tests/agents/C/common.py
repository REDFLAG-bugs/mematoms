"""Shared helpers for agent C tests (run every test via: python3 $S/harness.py py C <test.py>)."""
import glob, io, json, os, shutil, sys, time, contextlib
import umem

HOME = umem.HOME
BASE = umem.BASE
S = os.path.realpath(os.path.join(HOME, "..", "..", ".."))          # sandbox root
FIX = os.path.join(S, "fixtures")
WORK = os.path.join(HOME, "..", "work")
REAL = os.path.join(FIX, "real_session.jsonl")


def fresh():
    """Wipe the sandbox memory store (keep projects.json) and the LID auto-handoff dir; reset decisions.md."""
    for n in os.listdir(BASE):
        if n != "projects.json" and n != "projects":
            p = os.path.join(BASE, n)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for p in glob.glob(os.path.join(BASE, "projects", "*")):
        if "slowproj" not in p:          # t04 (8-minute run) keeps its own store
            shutil.rmtree(p, ignore_errors=True)
    shutil.rmtree(os.path.join(HOME, "LID", "codemix", "docs", "handoffs_auto"), ignore_errors=True)
    open(os.path.join(HOME, "LID", "codemix", "docs", "decisions.md"), "w").write("# Decisions\n\n### D1. Fixture (test)\n- x\n")


def lid():
    return umem.project(os.path.join(HOME, "LID"))


def auto_dir():
    return lid()["auto_dir"]


def hooklog():
    try:
        return open(os.path.join(BASE, "hook.log")).read()
    except OSError:
        return ""


def capture(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def write_transcript(path, records, raw_lines=()):
    with open(path, "wb") as fh:
        for r in records:
            fh.write((json.dumps(r) + "\n").encode())
        for l in raw_lines:
            fh.write(l)
    return path


def user(text, ts="2026-10-29T10:00:00"):
    return {"type": "user", "timestamp": ts, "message": {"role": "user", "content": text}}


def asst(text, ts="2026-10-29T10:00:05"):
    return {"type": "assistant", "timestamp": ts, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def tmp(name):
    d = os.path.join(WORK, "C_tmp")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def check(label, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    return cond
