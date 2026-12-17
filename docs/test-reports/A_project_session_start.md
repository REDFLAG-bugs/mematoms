# Agent A: project resolution and the SessionStart hook

Scope: `project()`, `session_start()`, `latest()`, `read()`, `register()` and `touch_index()` in `umem.py`.
Every run went through `harness.py` with sandbox A. `$S` = `/private/tmp/claude-502/-Users-example-LID/00000000-0000-0000-0000-000000000001/scratchpad/umem_sandbox`.

Run the tests again with:

```
python3 $S/harness.py py A $S/tests/A/test_project_resolution.py
python3 $S/harness.py py A $S/tests/A/test_session_start_files.py
python3 $S/harness.py py A $S/tests/A/test_stdin_env.py
python3 $S/harness.py py A $S/tests/A/test_latency.py
```

Each test prints `[PASS]` (correct behaviour) or `[BUG ]` (wrong behaviour) with the real output. The last outputs are saved next to the tests as `*.out`. Hooks run end to end through `harness.py hook A` (`_h.hook()`). Three cases run in-process (`import umem`) because the harness cannot express them: the off switches (the harness strips `UMEM_OFF` and `CLAUDE_UMEM_CHILD`), a missing projects.json (the harness check refuses to run without one) and a deleted process cwd.

## Summary

| id | finding | severity | reproduced | test file |
|----|---------|----------|------------|-----------|
| A1 | One non-UTF-8 byte in a handoff, decisions file, MEMORY.md, sessions.log or PROJECTS.md stops session-start from printing anything. A bad byte in PROJECTS.md breaks every project. | high | yes | test_session_start_files.py |
| A2 | projects.json that is valid JSON but has the wrong shape (a list, `"projects": null`, an entry without `root`, `"root": null`) turns off **every** hook event for every project, with no message to the user | high | yes | test_project_resolution.py |
| A3 | Different folders share one memory store (`a b` / `a-b`, `x.y` / `x_y`, `日本` / `中国`). Notes from one project show up in the other. | medium | yes | test_project_resolution.py |
| A4 | Once sessions.log is over 1 MB, "Recent sessions" keeps showing old lines from around the 1 MB mark, and the truncation marker is listed as if it were a session | medium | yes | test_session_start_files.py |
| A5 | The 30,000-char cut is silent. It drops the last sections and can stop in the middle of a file path. | medium | yes | test_session_start_files.py |
| A6 | `handoff_globs` written as a string, not a list, makes the newest file in the project root (for example a training log) the "Latest handoff" | medium | yes | test_project_resolution.py |
| A7 | MEMORY.md is looked up under the project root's folder, not the session cwd's folder. A session in `~/LID/codemix` (not a git repo) does not see that folder's memory. | medium (depends on how Claude Code names memory folders, which was not checked) | partly | test_project_resolution.py |
| A8 | A large non-UTF-8 file writes its **whole content** into hook.log on every session start (5 MB file: hook.log grows 5 MB) | low (only together with A1) | yes | test_session_start_files.py |
| A9 | NUL / ESC / other control bytes in a handoff go straight into the model context | low | yes | test_session_start_files.py |
| A10 | decisions file over 10 MB: the newest `###` headings are not listed | low | yes | test_session_start_files.py |
| A11 | Non-existent cwd inside a git repo: the project becomes the missing folder, not the repo | low | yes | test_project_resolution.py |
| A12 | cwd `/` is named "home". A registered root `/` never matches child folders. A relative root (`"LID"`) is ignored without warning. | low | yes | test_project_resolution.py |
| A13 | `UMEM_OFF` only works with exactly `1` (`true`, `yes` and `"1 "` do not switch the hook off) | low | yes | test_stdin_env.py |
| A14 | Payloads with no `session_id` all share one `unknown` row in the live table | low | yes | test_stdin_env.py |
| A15 | Deleted process cwd and no `cwd` in the payload: no output (`FileNotFoundError`) | low | yes | test_stdin_env.py |
| A16 | `touch_index` is never called at session start, so a new project is missing from PROJECTS.md until its first session ends. Parallel `touch_index` calls lose lines (1 of 30 kept). | low | yes | test_stdin_env.py |
| A17 | Character cuts (14,000 / 12,000 / 6,000 / 30,000) can split a Tamil letter from its vowel sign or virama. stdout is 4.4 times larger than the text because of `\uXXXX` escapes. | low | yes | test_session_start_files.py |

Latency: session-start costs about 15–30 ms of work plus about 95 ms for Python to start and import umem. A git subprocess adds about 14 ms and the `ps` walk in `claude_pid()` adds about 10–14 ms. Details are under "Things that worked".

---

## A1. One non-UTF-8 byte stops session-start (high)

**What I did.** I registered `~/play/fileproj` and put a single bad file in each place session-start reads.

**What happened.** In every case stdout was empty and only hook.log had the error:

```
[BUG ] handoff in cp1252 (smart quotes from Word): session-start still prints context
        stdout=''; hook.log: ["... session-start error: UnicodeDecodeError('utf-8', b'# Handoff\nUser said \x93ship it\x94 at 0.379 WER\n', 20, 21, 'invalid start byte')"]
[BUG ] handoff cut mid-UTF-8 sequence (e.g. head -c): session-start still prints context
[BUG ] binary file (PNG header) matched by the glob: session-start still prints context
[BUG ] decisions.md with one Latin-1 byte: session-start still prints context
[BUG ] MEMORY.md with one Latin-1 byte: session-start still prints context
[BUG ] bad byte in global PROJECTS.md: session-start still works (this project and ~/LID)
        fileproj ctx=False, LID ctx=False; hook.log: ["... UnicodeDecodeError('utf-8', b'- 2026-10-29 01:00 x `/x` - last prompt: caf\xe9\n', 44, 45, 'invalid continuation byte')"]
```

**Why.** `read()` catches only `OSError`. `UnicodeDecodeError` is a `ValueError`, so it travels up to `main()`, which logs it and prints nothing. The whole context is lost, not just the one bad file. PROJECTS.md is read by every project, so one bad byte there turns off session-start everywhere.

**Why it matters.** A new session starts with no handoff, decisions or memory, and nothing on screen says so. The grounding text that tells the model to answer only from recorded facts is also missing.

**How a user recovers today.** Look in `~/.claude/unified_memory/hook.log` for `session-start error: UnicodeDecodeError`. Then find the bad file and convert it:
`python3 -c "import sys;open(sys.argv[1],encoding='utf-8').read()" FILE` shows which file fails, and `iconv -f cp1252 -t utf-8 FILE > FILE.new && mv FILE.new FILE` fixes it. For a binary file matched by the glob, rename it or narrow the glob.

**Suggested fix.**
```diff
 def read(path, limit):
     try:
-        t = open(path, encoding="utf-8").read()
+        with open(path, encoding="utf-8", errors="replace") as fh:
+            t = fh.read(limit + 1)
     except OSError:
         return ""
```
Also give each section of `session_start` its own `try`, so one failing section cannot remove the others.

## A2. projects.json with the wrong shape turns off every hook (high)

**What I did.** I wrote JSON that is valid but has the wrong shape into the sandbox projects.json, then ran session-start and prompt.

**What happened.**
```
[BUG ] projects.json top-level list: hooks still work
        session-start stdout=''; prompt stdout=''; hook.log: [... AttributeError("'list' object has no attribute 'get'") ...]
[BUG ] projects.json "projects": null: ...  TypeError("'NoneType' object is not iterable")
[BUG ] projects.json entry without root: ... KeyError('root')
[BUG ] projects.json "root": null: ...      TypeError('expected str, bytes or os.PathLike object, not NoneType')
[BUG ] projects.json "projects" is a dict: ... TypeError('string indices must be integers')
```
An empty file, a missing file and broken JSON are all handled correctly (they fall back to the git root or the cwd).

**Why.** `project()` catches only `(OSError, ValueError)` around `json.load`, and reads `p["root"]` without checking it. `main()` calls `project()` for **every** event (session-start, prompt, pre-tool, post-tool, precompact, session-end), so all of them stop for all projects. That includes the context meter, the early handoff and the auto-compact handoff.

**How a user recovers today.** Check that the file has the right shape:
`python3 -c "import json;c=json.load(open('$HOME/.claude/unified_memory/projects.json'));assert isinstance(c,dict);[p['root'] for p in c['projects']]"`. Then fix the entry. hook.log shows the error on every event.

**Suggested fix.**
```diff
-    try:
-        regs = json.load(open(CONF)).get("projects", [])
-    except (OSError, ValueError):
-        regs = []
+    c = conf()                                   # already returns {} on OSError/ValueError
+    regs = c.get("projects") if isinstance(c, dict) else None
+    regs = [p for p in (regs if isinstance(regs, list) else []) if isinstance(p, dict) and isinstance(p.get("root"), str) and p["root"]]
```
If an entry is skipped, it would also help to write one line to hook.log, or to print a short note in the session-start output.

## A3. Different folders share one memory store (medium)

**What I did.** I started sessions in `~/play/a b` and `~/play/a-b`, then in `日本` and `中国`, then in `x.y` and `x_y`. Then I wrote `### N1. secret plan of project 'a b'` into the notes of `a b`.

**What happened.**
```
[BUG ] distinct dirs 'a b' and 'a-b' get distinct stores
        both -> -private-tmp-...-home-play-a-b
[BUG ] distinct dirs '日本' and '中国' get distinct stores
        both -> -private-tmp-...-home-play---
[BUG ] notes of 'a b' do not appear in a session in 'a-b'
        leaked: True
```

**Why.** `slug()` turns every character that is not `[A-Za-z0-9]` into `-`. Any two non-ASCII names of the same length end up the same (Tamil, Hindi, Japanese and so on), and so do `space`, `-`, `.` and `_`. Their handoffs/, raw/, sessions.log and notes.md become shared.

**How a user recovers today.** Rename one of the folders. Then move its lines out of the shared `notes.md` and `sessions.log` by hand.

**Suggested fix.** Keep `slug()` for the MEMORY.md path, because that has to match Claude Code's folder name. For umem's own store, add a short hash:
`best["store"] = os.path.join(BASE, "projects", slug(root)[:120] + "-" + hashlib.sha1(root.encode()).hexdigest()[:8])`.
Existing stores need a one-time move.

## A4. "Recent sessions" stays old once sessions.log is over 1 MB (medium)

**What I did.** I wrote 12,000 old session lines (about 3 MB) and then one `NEWEST01` line.

**What happened.**
```
[BUG ] sessions.log > 1 MB: newest session is shown
        section shows:
          - 2026-01-01 00:00 session old04604 ...
          - 2026-01-01 00:00 session old04605 ...
          - 2026-01-01 00:00 session old04606 ...
          - 2026-01-01 00:00 
```
The last "session" in that list is really the cut-off line followed by `[... truncated; full file: ...]`.

**Why.** `read(..., 10**6)` keeps the **first** 1 MB and `splitlines()[-6:]` takes the end of that part. From then on the section stays the same forever. Each session adds about 250 bytes, so this starts after roughly 4,000 sessions and handoffs.

**How a user recovers today.** `tail -n 500 sessions.log > s && mv s sessions.log` in the project store.

**Suggested fix.** Read the end of the file instead: `fh.seek(max(0, size - 64_000))`, then take the last 6 lines. Rotating sessions.log in `session_end` would also work.

## A5. The 30,000-char cut is silent (medium)

**What I did.** I built a context larger than 30,000 chars from a manual handoff, an automatic handoff, decisions, MEMORY.md and sessions.log.

**What happened.**
```
[PASS] overflowing context: stdout is still valid JSON
[BUG ] overflowing context: cut is announced and later sections survive
        len=30000, sections lost without notice: ['## Recent sessions in this project', '## Recently active projects']; context ends with 'example-proj-00000000-0000-0000-0000-000000'
```
The JSON is never broken, because the cut happens on the Python string before `json.dumps`. But the context ends in the middle of a path and gives the model no sign that anything is missing. Each section has its own cap: 14,000 + 12,000 + 6,000 + 12×150 + 6 lines + 8 lines. Those add up to more than 30,000, so a full project can easily go over.
Not checked here, because real `claude` is not allowed: whether Claude Code accepts 30,000 chars of `additionalContext` or cuts or saves it at a lower limit. Check this with one real session.

**How a user recovers today.** Shorten the handoff or MEMORY.md. Otherwise, open the files listed in the header yourself.

**Suggested fix.** Give each section its own size budget and leave out the lower-priority sections whole. If anything is cut, end with `\n[context cut at 30,000 chars; omitted: <section names>]`.

## A6. `handoff_globs` given as a string (medium)

**What I did.** I set `"handoff_globs": "docs/HANDOFF_*.md"` (a string, not a list).

**What happened.**
```
[BUG ] handoff_globs as a string picks the handoff
        picked .../home/play/strglob/big_training.log
```

**Why.** Python loops over the string one character at a time. `glob(root/"*")` matches everything in the root, and `latest()` then picks the newest file. That file is read into context as "Latest handoff".

**How a user recovers today.** Write the value as a list: `["docs/HANDOFF_*.md"]`.

**Suggested fix.** `globs = proj.get("handoff_globs", []); globs = [globs] if isinstance(globs, str) else globs`.

## A7. MEMORY.md path comes from the project root, not the session cwd (medium, partly reproduced)

**What I did.** I put a MEMORY.md under `~/.claude/projects/<slug(~/LID/codemix)>/memory/` and started a session in `~/LID/codemix`. `~/LID` is registered and is not a git repo.

**What happened.**
```
[BUG ] MEMORY.md of the session's own Claude Code project dir (~/LID/codemix) is shown
        umem looks only at .../.claude/projects/-private-tmp-...-home-LID/memory/MEMORY.md
```
umem only reads the memory folder of the registered root. Claude Code names its project folder after the git root, or the cwd outside git. I could not check that rule without a real `claude`. If it holds, a session started in a subfolder of a non-git registered root gets the wrong MEMORY.md, or none. The same applies to a cwd reached through a symlink, because umem resolves the real path and Claude Code may not.

**How a user recovers today.** Start sessions from the registered root itself, or keep MEMORY.md under the root's folder.

**Suggested fix.** Try `slug(session cwd)`, then `slug(git root)`, then `slug(registered root)`, and use the first MEMORY.md that exists.

## A8. hook.log fills up with file contents (low)

```
[BUG ] 5 MB cp1252 handoff: hook.log grows by a short error line
        hook.log grew by 5.0 MB in one session start
```
`log(f"{event} error: {e!r}")` writes the repr of `UnicodeDecodeError`, and that repr contains the whole decoded bytes object. This repeats on every session start until the file is fixed.
**Recovery:** truncate hook.log.
**Fix:** `log(f"{event} error: {type(e).__name__}: {str(e)[:300]}")`. Also, A1's `errors="replace"` stops this error from happening at all.

## A9. Control bytes go into the context (low)

```
[BUG ] control bytes (NUL, ESC) in a handoff are not passed to the model
        context contains NUL=True, ESC=True
```
**Recovery:** clean the file.
**Fix:** `re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)` in `read()`.

## A10. decisions file over 10 MB hides the newest headings (low)

```
[BUG ] decisions > 10 MB: newest heading D999 is listed
        listed headings: ['D1. first']; 329 ms
```
**Why:** the same "keep the first N" read as A4, but the limit here is 10 MB.
**Recovery:** move old decisions to an archive file.
**Fix:** read the end of the file, as in A4.

## A11. Non-existent cwd inside a git repo (low)

```
[BUG ] non-existent cwd inside a git repo resolves to the repo
        got 'deleted_subdir' at .../home/play/repo/deleted_subdir
```
`git -C <missing>` fails, so the root becomes the missing folder. That gives a new, empty store and a live-table row with a project name nobody chose.
**Recovery:** `cd` to a folder that exists and start again.
**Fix:** go up to the nearest folder that exists before running `git`.

## A12. Edge cases around `/` and relative roots (low)

```
[BUG ] '/' as cwd gets a sensible name          -> got name 'home' at '/'
[BUG ] registered root '/' contains every cwd   -> got 'plain dir' (root + os.sep == '//')
[BUG ] relative root 'LID' matches ~/LID         -> got 'LID' at .../home/LID (relative root silently ignored)
```
**Fix:** use `name = basename(root) or "root"`. Match with `os.path.commonpath([cwd, root]) == root`. Resolve relative roots against `~` (or reject them with a log line).

## A13. `UMEM_OFF` only works with exactly `1` (low)

`UMEM_OFF=1` and `CLAUDE_UMEM_CHILD=1` both work: there is no output and no live row. `true`, `yes` and `"1 "` do not switch the hook off: `hook ran and printed 1441 bytes`.
**Fix:** `os.environ.get("UMEM_OFF", "").strip().lower() in ("1", "true", "yes", "on")`.

## A14. Sessions with no `session_id` share one row (low)

```
[BUG ] two sessions without session_id are both registered
        live rows for 'unknown': [('unknown', '.../home/play')]
```
Claude Code always sends `session_id`, so this matters only for hand-made or broken payloads.
**Fix:** skip `register()` when there is no session_id.

## A15. Deleted process cwd and no `cwd` in the payload (low)

`project(None)` calls `os.getcwd()`, which raises `FileNotFoundError`. The result is no output, and hook.log gets `session-start error: FileNotFoundError(2, ...)`. Claude Code normally sends `cwd`, so this is rare.
**Fix:** `try: os.getcwd() except OSError: HOME`.

## A16. `touch_index` at session start, and the race (low)

`session_start` does not call `touch_index`, so a project that is new today is missing from "Recently active projects" until a session ends there (`PROJECTS.md has no line for it after session-start`). `touch_index` reads, changes and rewrites the file with no lock, and `open(path, "w")` empties the file before writing. With 30 writers started at the same moment, `PROJECTS.md kept 1 of 30 lines`. That is an extreme setup. In practice two sessions ending at once can drop a line.
**Recovery:** the next session-end for each project writes its line again.
**Fix:** take an `fcntl.flock` on a lock file, write to a temp file, then `os.replace`.

## A17. Cuts that split a letter, and output size (low)

```
[BUG ] Tamil handoff cut at 14,000 chars ends on a whole grapheme
        handoff part ends with '் தமிழ' (last char TAMIL LETTER LLLA); next char in file would be TAMIL SIGN VIRAMA
        output size: 25965 chars of context -> 114267 bytes on stdout (ensure_ascii escapes Tamil as \uXXXX)
```
The cut never breaks a byte sequence or the JSON. It only splits letters made of several code points, which shows wrong text at the cut.
**Fix (optional):** move the cut back to just before the last whitespace. Use `json.dumps(..., ensure_ascii=False)` for output about 4 times smaller.

---

## Things I tested that worked

- A registered root matches both the root itself and folders nested inside it. A neighbour folder with the same prefix (`~/LID2`) is correctly **not** treated as `~/LID`.
- A root written as `~/LID/` (with `~` and a trailing slash) works.
- With two nested registered roots, the longer one wins (`inner cwd -> INNER, outer cwd -> OUTER`).
- The git root is used for an unregistered folder inside a repo. A plain folder with a space in its name, a unicode folder name (`தமிழ் ப்ராஜெக்ட்`), HOME as the cwd, and a cwd reached through a symlink into a registered root all resolve correctly.
- A missing, empty or broken projects.json falls back quietly to the git root or the cwd.
- A handoff glob that matches nothing produces valid output with the "No handoff or notes yet" hint. A folder that matches the glob is ignored.
- A missing decisions file and a missing MEMORY.md do not crash anything.
- Huge handoffs (2 MB and 50 MB) are cut to 14,000 chars with a `[... truncated; full file: ...]` marker. Hook time stayed at 244 / 269 ms end to end, the same as for small files. Note that the whole file is still loaded into RAM before the cut.
- The output stays valid JSON even when the context goes over 30,000 chars.
- Empty stdin, stdin that is not JSON, `{"cwd": null}` and `{"cwd": ""}` all fall back to the hook process's cwd and still print context. A JSON list as stdin, or a number as cwd, gives no output, exits 0 and logs the error.
- `UMEM_OFF=1` and `CLAUDE_UMEM_CHILD=1` give no output and register nothing (`live rows 37->37`).
- Latency (`test_latency.py`, median of 15 runs, interleaved because other agents were loading the machine, load average about 7):

```
harness baseline (empty python file)  median 173–179 ms
registered root (~/LID)               median 235.6 ms   => hook's own cost ~62 ms
git repo subdir                       median 249.7 ms   => ~77 ms
plain non-git dir                     median 250.7 ms   => ~77 ms
in-process: project() registered 0.1 ms | project() git/plain 13.5–14.1 ms | git rev-parse 13.7 ms
            claude_pid() ps walk 10.5 ms | session_start() whole 0.8 ms | python start-up + import umem 97 ms
```
  For a new session, session-start costs about 95 ms (Python start-up and import) + 14 ms (git, unregistered folders only) + 10–14 ms (`ps` walk) + about 1 ms of work, so roughly 110–125 ms. Earlier runs under heavier load had single-run spikes of 0.6–1.0 s.

## Guard

```
$ python3 $S/harness.py guard verify
GUARD FAILED, changed:
- /Users/example/.claude/unified_memory/projects.json
```
I did not change this file, and here is why I think so:
- The real file's last change was at 01:48:27 (`stat`), and it is now 623 bytes.
- At that moment, agent A's hook.log and live table show no activity.
- A's projects.json writes all go through `_h.conf_text()`. It writes only `$S/agents/A/home/.claude/unified_memory/projects.json`, and `_h.py` asserts that `HOME` is inside `$S/agents/A`.
- No A test mentions the real path.

I did not read the real file's content. Someone should check whether the user, the parent session or another agent edited it, and take a new snapshot if the change was intended.
