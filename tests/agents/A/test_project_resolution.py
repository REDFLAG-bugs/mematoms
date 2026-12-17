"""Project resolution through the real session-start hook.
Run: python3 $S/harness.py py A $S/tests/A/test_project_resolution.py"""
import json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _h import *  # noqa: F401,F403

shutil.rmtree(PLAY, ignore_errors=True)


def header(data, **kw):
    rc, out, err, ms = hook("session-start", data, **kw)
    c = ctx(out)
    m = re.match(r"# Unified memory \(SessionStart hook\) — project (.*) at (.*)", c or "")
    return (m.group(1), m.group(2)) if m else (None, None), out, err


def store_line(data):
    rc, out, err, ms = hook("session-start", data)
    m = re.search(r"Memory store for this project: (\S+) \(", ctx(out) or "")
    return m.group(1) if m else None


real = lambda p: os.path.realpath(p)

# --- registered root: exact, nested subdir, sibling with same prefix
(n, r), *_ = header({"session_id": "r1", "cwd": LID})
check("registered root, exact cwd", r == real(LID), f"got {n!r} at {r}")
sub = os.path.join(LID, "codemix", "docs")
(n, r), *_ = header({"session_id": "r2", "cwd": sub})
check("registered root, nested cwd", r == real(LID), f"got {n!r} at {r}")
sib = mkdir("..", "LID2")  # HOME/LID2: shares the prefix "LID" but is not under it
(n, r), *_ = header({"session_id": "r3", "cwd": sib})
check("sibling dir with same prefix (~/LID2) is NOT ~/LID", r == real(sib), f"got {n!r} at {r}")

# --- root with ~ and trailing slash
with conf_text(conf_with(projects=[{"root": "~/LID/", "name": "tilde-slash"}])):
    (n, r), *_ = header({"session_id": "r4", "cwd": sub})
check("root '~/LID/' (tilde + trailing slash)", n == "tilde-slash" and r == real(LID), f"got {n!r} at {r}")

# --- two nested registered roots: longest wins
outer, inner = mkdir("outer"), mkdir("outer", "inner", "x")
with conf_text(conf_with(projects=[{"root": outer, "name": "OUTER"}, {"root": os.path.join(outer, "inner"), "name": "INNER"}])):
    (n1, _), *_ = header({"session_id": "r5", "cwd": inner})
    (n2, _), *_ = header({"session_id": "r6", "cwd": outer})
check("nested registered roots: longest wins", (n1, n2) == ("INNER", "OUTER"), f"inner cwd -> {n1}, outer cwd -> {n2}")

# --- git root vs plain cwd
repo = mkdir("repo")
subprocess.run(["git", "init", "-q", repo], check=True)
deep = mkdir("repo", "src", "pkg")
(n, r), *_ = header({"session_id": "r7", "cwd": deep})
check("git root used for unregistered cwd inside a repo", r == real(repo), f"got {n!r} at {r}")
plain = mkdir("plain dir")
(n, r), *_ = header({"session_id": "r8", "cwd": plain})
check("plain (non-git) cwd with a space", r == real(plain) and n == "plain dir", f"got {n!r} at {r}")

# --- non-existent cwd inside a git repo: git -C fails, so the project becomes the missing path, not the repo
gone = os.path.join(repo, "deleted_subdir")
(n, r), *_ = header({"session_id": "r9", "cwd": gone})
check("non-existent cwd inside a git repo resolves to the repo", r == real(repo), f"got {n!r} at {r}")

# --- symlink cwd into a registered root
link = os.path.join(PLAY, "link_to_codemix")
os.symlink(os.path.join(LID, "codemix"), link)
(n, r), *_ = header({"session_id": "r10", "cwd": link})
check("symlinked cwd resolves to the registered root", r == real(LID), f"got {n!r} at {r}")

# --- unicode cwd
uni = mkdir("தமிழ் ப்ராஜெக்ட்")
(n, r), out, _ = header({"session_id": "r11", "cwd": uni})
check("unicode cwd", r == real(uni), f"got {n!r} at {r}")

# --- HOME and / as cwd
(n, r), *_ = header({"session_id": "r12", "cwd": HOME})
check("HOME as cwd -> project HOME", r == real(HOME), f"got {n!r} at {r}")
(n, r), *_ = header({"session_id": "r13", "cwd": "/"})
check("'/' as cwd gets a sensible name", n not in ("home",), f"got name {n!r} at {r!r} (name 'home' although the root is '/')")

# --- root '/' registered as a catch-all never matches children
with conf_text(conf_with(projects=[{"root": "/", "name": "CATCHALL"}])):
    (n, r), *_ = header({"session_id": "r14", "cwd": plain})
check("registered root '/' contains every cwd", n == "CATCHALL", f"got {n!r} at {r} (root + os.sep == '//')")

# --- relative root is resolved against the hook process cwd, not HOME
with conf_text(conf_with(projects=[{"root": "LID", "name": "RELATIVE"}])):
    (n, r), *_ = header({"session_id": "r15", "cwd": LID})
check("relative root 'LID' matches ~/LID", n == "RELATIVE", f"got {n!r} at {r} (relative root silently ignored)")

# --- projects.json missing / empty / malformed -> should fall back quietly
# (missing is tested in-process: the harness itself refuses to run when the sandbox projects.json is absent)
import umem
umem.CONF = os.path.join(PLAY, "no_such_projects.json")
r = umem.project(sub)["_root"]
check("projects.json missing: falls back to git root / cwd", r == real(sub), f"got {r}")
umem.CONF = CONF
for label, text in (("empty", ""), ("malformed", "{not json")):
    with conf_text(text):
        (n, r), out, _ = header({"session_id": "r16", "cwd": sub})
    check(f"projects.json {label}: falls back to git root / cwd", r == real(sub), f"got {n!r} at {r}")

# --- projects.json valid JSON but wrong shape -> project() raises, EVERY hook gives no output
for label, text in (("top-level list", "[]"),
                    ('"projects": null', json.dumps({"projects": None})),
                    ("entry without root", json.dumps({"projects": [{"name": "x"}]})),
                    ('"root": null', json.dumps({"projects": [{"root": None}]})),
                    ('"projects" is a dict', json.dumps({"projects": {"root": "~/LID"}}))):
    before = log_size()
    with conf_text(text):
        (n, r), out, _ = header({"session_id": "r17", "cwd": sub})
        rc2, out2, *_ = hook("prompt", {"session_id": "r17", "cwd": sub, "prompt": "hi", "transcript_path": "/nonexistent"})
    new = log_tail(2) if log_size() > before else []
    check(f"projects.json {label}: hooks still work", out.strip() != "" and out2.strip() != "",
          f"session-start stdout={out.strip()[:60]!r}; prompt stdout={out2.strip()[:60]!r}; hook.log: {new}")

# --- handoff_globs given as a string instead of a list: iterates characters, globs root/'*'
proj = mkdir("strglob")
os.makedirs(os.path.join(proj, "docs"), exist_ok=True)
open(os.path.join(proj, "docs", "HANDOFF_1.md"), "w").write("# the real handoff\n")
open(os.path.join(proj, "big_training.log"), "w").write("step 1 loss 9.9\n" * 2000)
with conf_text(conf_with(projects=[{"root": proj, "name": "strglob", "handoff_globs": "docs/HANDOFF_*.md"}])):
    rc, out, *_ = hook("session-start", {"session_id": "r18", "cwd": proj})
c = ctx(out) or ""
m = re.search(r"## Latest handoff: (\S+)", c)
check("handoff_globs as a string picks the handoff", bool(m) and m.group(1).endswith("HANDOFF_1.md"),
      f"picked {m.group(1) if m else None}")

# --- slug collisions: different directories share one store
pairs = [("a b", "a-b"), ("日本", "中国"), ("x.y", "x_y")]
for a, b in pairs:
    pa, pb = mkdir(a), mkdir(b)
    sa, sb = store_line({"session_id": "r19", "cwd": pa}), store_line({"session_id": "r20", "cwd": pb})
    check(f"distinct dirs {a!r} and {b!r} get distinct stores", sa != sb, f"both -> {os.path.basename(sa or '')}")
# show the consequence: a note written for 'a b' appears in 'a-b'
st = store_line({"session_id": "r21", "cwd": os.path.join(PLAY, "a b")})
os.makedirs(st, exist_ok=True)
open(os.path.join(st, "notes.md"), "w").write("### N1. secret plan of project 'a b'\n")
rc, out, *_ = hook("session-start", {"session_id": "r22", "cwd": os.path.join(PLAY, "a-b")})
leak = "secret plan of project 'a b'" in (ctx(out) or "")
check("notes of 'a b' do not appear in a session in 'a-b'", not leak, "leaked: " + str(leak))
os.remove(os.path.join(st, "notes.md"))

# --- MEMORY.md is looked up under slug(project root), not slug(session cwd).
# Claude Code keeps auto-memory per project dir: git root, or the cwd outside git (assumption - not checkable without real claude).
# ~/LID is not a git repo, so a session started in ~/LID/codemix has its Claude Code memory under slug(~/LID/codemix).
import umem
cm = os.path.join(LID, "codemix")
cc_mem = os.path.join(HOME, ".claude", "projects", umem.slug(real(cm)), "memory", "MEMORY.md")
os.makedirs(os.path.dirname(cc_mem), exist_ok=True)
open(cc_mem, "w").write("- [codemix memory](x.md) MARKER_CODEMIX_MEMORY\n")
rc, out, *_ = hook("session-start", {"session_id": "r23", "cwd": cm})
check("MEMORY.md of the session's own Claude Code project dir (~/LID/codemix) is shown",
      "MARKER_CODEMIX_MEMORY" in (ctx(out) or ""), f"umem looks only at {umem.project(cm)['memory']}")
os.remove(cc_mem)

done()
