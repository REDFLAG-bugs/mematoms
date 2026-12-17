"""session-start with odd handoff / decisions / MEMORY.md / sessions.log / PROJECTS.md files, and the 30,000-char output cut.
Run: python3 $S/harness.py py A $S/tests/A/test_session_start_files.py"""
import json, os, re, shutil, sys, time, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _h import *  # noqa: F401,F403
import umem

ROOT = os.path.join(PLAY, "fileproj")
shutil.rmtree(ROOT, ignore_errors=True)
DOCS = os.path.join(ROOT, "docs")
os.makedirs(os.path.join(DOCS, "auto"), exist_ok=True)
CONFTXT = conf_with(projects=[{"root": ROOT, "name": "fileproj", "handoff_globs": ["docs/HANDOFF_*.md"],
                               "decisions": "docs/decisions.md", "auto_handoff_dir": "docs/auto"}])
SLUG = umem.slug(os.path.realpath(ROOT))
STORE = os.path.join(BASE, "projects", SLUG)
MEMDIR = os.path.join(HOME, ".claude", "projects", SLUG, "memory")
os.makedirs(MEMDIR, exist_ok=True)
os.makedirs(STORE, exist_ok=True)
H = os.path.join(DOCS, "HANDOFF_2026.md")
DEC = os.path.join(DOCS, "decisions.md")
MEM = os.path.join(MEMDIR, "MEMORY.md")
SESS = os.path.join(STORE, "sessions.log")
PJ = os.path.join(BASE, "PROJECTS.md")


def clean():
    for p in (H, DEC, MEM, SESS):
        if os.path.isfile(p):
            os.remove(p)
    for p in os.listdir(os.path.join(DOCS, "auto")):
        os.remove(os.path.join(DOCS, "auto", p))


def run(sid):
    rc, out, err, ms = hook("session-start", {"session_id": sid, "cwd": ROOT})
    return ctx(out), out, ms


with conf_text(CONFTXT):
    # 1. glob matches nothing / matches a directory
    clean()
    c, out, ms = run("f1")
    check("handoff glob matches nothing: still valid output with the 'No handoff' hint", c is not None and "No handoff or notes yet" in c)
    os.makedirs(os.path.join(DOCS, "HANDOFF_dir.md"), exist_ok=True)
    c, out, ms = run("f2")
    check("handoff glob matching a directory is ignored", c is not None and "Latest handoff" not in c)
    os.rmdir(os.path.join(DOCS, "HANDOFF_dir.md"))

    # 2. non-UTF-8 files: one bad byte silences the whole hook
    for label, path, data in (
            ("handoff in cp1252 (smart quotes from Word)", H, "# Handoff\nUser said \x93ship it\x94 at 0.379 WER\n".encode("latin-1")),
            ("handoff cut mid-UTF-8 sequence (e.g. head -c)", H, "# Handoff தமிழ்".encode()[:-1]),
            ("binary file (PNG header) matched by the glob", H, b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256))),
            ("decisions.md with one Latin-1 byte", DEC, b"### D1. caf\xe9 decision\n"),
            ("MEMORY.md with one Latin-1 byte", MEM, b"- [x](x.md) \xe9\n")):
        clean()
        open(path, "wb").write(data)
        before = log_size()
        c, out, ms = run("f3")
        new = log_tail(1) if log_size() > before else []
        check(f"{label}: session-start still prints context", c is not None, f"stdout={out.strip()[:40]!r}; hook.log: {new}")
    # a large non-UTF-8 file: the UnicodeDecodeError repr holds the WHOLE file, and it goes into hook.log on every session start
    clean()
    open(H, "wb").write(b"\x93" + b"x" * 5_000_000)
    s0 = os.path.getsize(HOOKLOG)
    run("f3b")
    grow = os.path.getsize(HOOKLOG) - s0
    check("5 MB cp1252 handoff: hook.log grows by a short error line", grow < 10_000, f"hook.log grew by {grow / 1e6:.1f} MB in one session start")
    # trim the giant line back out so later tests stay readable
    lines = open(HOOKLOG, encoding="utf-8", errors="replace").read().splitlines()
    open(HOOKLOG, "w").write("\n".join(l if len(l) < 2000 else l[:300] + " ...[trimmed by test]" for l in lines) + "\n")
    clean()

    # PROJECTS.md is shared by ALL projects: one bad byte there silences session-start everywhere
    bak = open(PJ, "rb").read() if os.path.isfile(PJ) else None
    open(PJ, "ab").write(b"- 2026-10-29 01:00 x `/x` - last prompt: caf\xe9\n")
    c1, *_ = run("f4")
    rc, out2, *_ = hook("session-start", {"session_id": "f4b", "cwd": LID})
    check("bad byte in global PROJECTS.md: session-start still works (this project and ~/LID)",
          c1 is not None and ctx(out2) is not None, f"fileproj ctx={c1 is not None}, LID ctx={ctx(out2) is not None}; hook.log: {log_tail(1)}")
    if bak is None:
        os.remove(PJ)
    else:
        open(PJ, "wb").write(bak)

    # 3. NUL bytes (valid UTF-8) pass straight into the model context
    open(H, "wb").write(b"# Handoff\x00\x00 with NULs\x07\x1b[31m red\n")
    c, out, ms = run("f5")
    check("control bytes (NUL, ESC) in a handoff are not passed to the model", c is not None and "\x00" not in c and "\x1b" not in c,
          f"context contains NUL={chr(0) in (c or '')}, ESC={chr(27) in (c or '')}")
    clean()

    # 4. huge handoffs: content is cut at 14,000 chars but the whole file is read first
    for mb in (2, 50):
        open(H, "w").write(("line of a very long handoff 0123456789 abcdefghij\n" * 20) * (mb * 1000))
        c, out, ms = run("f6")
        sz = os.path.getsize(H) / 1e6
        ok = c is not None and "[... truncated; full file:" in c
        check(f"{sz:.0f} MB handoff: truncated with a marker, hook time {ms:.0f} ms", ok and ms < 1000, f"len(context)={len(c or '')}, {ms:.0f} ms")
    clean()

    # 5. decisions: missing is fine; > 10 MB hides the newest headings
    c, out, ms = run("f7")
    check("decisions file missing: no crash", c is not None)
    with open(DEC, "w") as fh:
        fh.write("### D1. first\n" + ("filler text for an old decision body\n" * 290000))   # ~10.7 MB
        fh.write("### D999. NEWEST decision\n")
    c, out, ms = run("f8")
    heads = re.findall(r"^- (D[0-9]+[.].*)$", c or "", re.M)
    check("decisions > 10 MB: newest heading D999 is listed", c is not None and "D999" in c, f"listed headings: {heads}; {ms:.0f} ms")
    clean()

    # 6. sessions.log > 1 MB: 'Recent sessions' shows lines from the 1 MB mark, not the newest, plus the truncation marker as a 'session'
    with open(SESS, "w") as fh:
        for i in range(12000):
            fh.write(f"- 2026-01-01 00:00 session old{i:05d} (exit, 3 prompts, cwd {ROOT}): first “x” … last “y”\n")
        fh.write("- 2026-10-29 09:00 session NEWEST01 (exit, 9 prompts): first “newest” … last “newest”\n")
    c, out, ms = run("f9")
    sec = (c or "").split("## Recent sessions in this project\n")[-1].split("\n\n")[0]
    check("sessions.log > 1 MB: newest session is shown", "NEWEST01" in sec, "section shows:\n          " + sec.replace("\n", "\n          ")[:700])
    clean()

    # 7. the 30,000-char cut: build a context that overflows
    open(H, "w").write("# Manual handoff\n" + ("m" * 99 + "\n") * 200)
    time.sleep(0.05)
    open(os.path.join(DOCS, "auto", "AUTO_HANDOFF_2026-10-29_000000_x.md"), "w").write("# Auto\n" + ("a" * 99 + "\n") * 200)
    open(DEC, "w").write("".join(f"### D{i}. " + "d" * 200 + "\n" for i in range(20)))
    open(MEM, "w").write(("- [memory line](x.md) " + "k" * 70 + "\n") * 100)
    open(SESS, "w").write("".join(f"- 2026-10-29 session s{i} " + "s" * 300 + "\n" for i in range(6)))
    c, out, ms = run("f10")
    try:
        json.loads(out)
        valid = True
    except ValueError:
        valid = False
    check("overflowing context: stdout is still valid JSON", valid)
    lost = [s for s in ("## Project memory index", "## Recent sessions in this project", "## Recently active projects") if s not in c]
    check("overflowing context: cut is announced and later sections survive",
          not lost and "truncated" in c[-200:], f"len={len(c)}, sections lost without notice: {lost}; context ends with {c[-40:]!r}")

    # Tamil text: the cut lands inside a grapheme (consonant kept, its vowel sign dropped); no notice
    open(H, "w").write("# Handoff\n" + "தமிழ் " * 6000)
    os.remove(os.path.join(DOCS, "auto", "AUTO_HANDOFF_2026-10-29_000000_x.md"))
    open(MEM, "w").write(("- [நினைவு](x.md) " + "கொ" * 2000 + "\n") * 3)
    c, out, ms = run("f11")
    hand = c.split("## Latest handoff:")[1].split("\n", 1)[1].split("\n[... truncated")[0]
    last = hand[-1]
    check("Tamil handoff cut at 14,000 chars ends on a whole grapheme",
          unicodedata.category(last) not in ("Lo",) or hand.endswith("் "),
          f"handoff part ends with {hand[-6:]!r} (last char {unicodedata.name(last)}); next char in file would be "
          f"{unicodedata.name(open(H, encoding='utf-8').read()[len(hand) + len('')])}")
    print(f"        output size: {len(c)} chars of context -> {len(out.encode())} bytes on stdout (ensure_ascii escapes Tamil as \\uXXXX)")
    clean()

done()
