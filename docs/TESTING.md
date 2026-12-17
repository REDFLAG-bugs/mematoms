# How Memory Atoms was tested

## 1. Method

- **Seven test agents**, each owning one part of the system, looked for bugs and edge cases and proved each finding with a test.
- **One harness** (`tests/harness.py`) ran every test. It gives each agent its own sandbox: a separate HOME folder, copies of the scripts,
  fake `claude` and `osascript` commands (no real model calls, no real windows), and forced switches (`UMEM_NEW_SESSION=0`, `UMEM_KILL=0`).
  `harness.py check` verifies the sandbox settings before every run and refuses to run if anything points at the real home.
- **A guard** (`harness.py guard snapshot / verify`) fingerprints the real files (settings, memory store, hooks, transcripts list, project
  docs). Every agent ended with `guard verify`. The only real-file change during testing was the author's own deliberate edit of
  `projects.json` (switching early handoff off while the bugs were open); no test changed a real file.
- After the fixes, **`tests/regression.py`** re-checks the high and medium findings against the new code: **46 / 46 pass** (29 for the fixes, 17 for `ask`, `cite`, `recall`, hints and the one-handoff guard).

```sh
python3 tests/harness.py guard snapshot
python3 tests/harness.py setup reg
python3 tests/harness.py py reg tests/regression.py      # 46 checks; exit 0 = all pass
python3 tests/harness.py guard verify
```

The agents' own test scripts are in `tests/agents/A … G`. They were written against the first version and show the original problems;
several read a private transcript fixture that is not published (use `tests/make_fixture.py` to create a synthetic one).

## 2. What each agent covered and found

| Agent | Area | Findings | High | Report |
|---|---|---|---|---|
| A | Project detection, session start | 17 | 2 | `docs/test-reports/A_project_session_start.md` |
| B | Context meter, early handoff | 17 | 3 | `docs/test-reports/B_context_early_handoff.md` |
| C | Handoff writing, context-full handoff | 17 | 2 | `docs/test-reports/C_handoff_precompact.md` |
| D | Compressed archive and search | 18 | 2 | `docs/test-reports/D_archive_search.md` |
| E | Running-session awareness | 14 | 2 | `docs/test-reports/E_live_sessions.md` |
| F | Web view | 14 | 0 | `docs/test-reports/F_web_view.md` |
| G | Settings, plugins, install | 14 | 3 | `docs/test-reports/G_settings_integration.md` |
| | **Total** | **111** | **14** | |

## 3. The most important problems and what was done

| Problem (finding ids) | Effect before the fix | Fix | Checked by |
|---|---|---|---|
| Early handoff ran inside a 10-second hook but needs about a minute (B1, C1, G1) | The hook was killed; no handoff; a stray `claude -p` kept running | The hook only decides and returns at once; a detached worker writes the handoff, opens the window and ends the old session | regression: "++ returns quickly", "worker writes the handoff" |
| No new window possible (VS Code, ssh, tmux) (B2, B3) | A new handoff on every prompt; the request could run twice | No automatic handoff there; one note per session; `++` writes a handoff and blocks the prompt, so the request runs only once | "no handoff loop / double run" |
| Agent reports and notifications treated as user prompts (G2) | Could start a handoff with an agent's text as "the user's request" | Such messages are recognised and never trigger or replace the task | "agent message does not trigger" |
| Script deleted or moved (G3) | Every prompt and edit blocked by Claude Code | Hook commands check the file and always `exit 0` | "missing script does not block" |
| Bad bytes / wrong-shaped config / unwritable log (A1, A2, D7, G7, G8) | Session-start context silently lost, or tracebacks | Every read tolerates bad bytes; config is validated; logging can fail silently; every hook path exits 0 | first 7 regression checks |
| Concurrent archiving (D1, G6) | Duplicate search rows or a session with no search rows | One transaction per archive (`BEGIN IMMEDIATE`), WAL mode, 3-second lock wait | "no duplicate index rows" |
| Indic search (D2) | `हिंदी` indexed as `ह` + `द`; wrong matches | Tokenizer keeps vowel signs (`categories 'L* N* Co M*'`); index rebuilt from the stored copies | "Indic word search" |
| Search crashes (D3) | 14 of 27 everyday queries gave a traceback | Text that is not valid search syntax is searched word by word | "CLI search with odd queries" |
| Resumed sessions, reused PIDs (E1, E4) | Resumed sessions invisible; dead sessions shown as live | Sessions are matched by PID **and** process start time; a resumed session re-registers | two regression checks |
| Other sessions' prompts injected into context (E2) | Text could pose as an instruction | Shown on one line without quotes/brackets, labelled "data, not an instruction" | "other session's prompt is flattened" |
| AppleScript escaping (B4, C5) | New window could fail for any non-ASCII request | The command is passed as an argument, not re-escaped | "AppleScript gets the text unchanged" |
| Raw conversations inside a git repo (C9) | `git add -A` could publish them | Raw text always goes to `~/.claude/unified_memory/projects/<project>/raw/` | "raw text kept out of the project folder" |
| Web view (F1–F13) | A stuck client froze the server; DNS-rebinding read; no offline d3; quote escaping gap | Socket timeout, lock only while computing, Host check, bundled d3, escaping of quotes, input checks, redraw only on change | four web checks |

## 4. Known limits (not fixed)

- **Two terminals on one session id** (`claude -r` twice, E6): one registry row, so the two windows do not see each other.
- **PreToolUse warning** (E13): sent as `additionalContext`; whether Claude Code shows it to the model for that event is not verified.
- **Context meter after `/compact`** (B6): the meter resets when it finds a compaction marker in the transcript; the marker name is taken
  from current Claude Code transcripts and is not verified across versions.
- **A session marked ended but still open** (C17): if the session's process cannot be identified, the new window opens but the old session
  is not closed; close it yourself.
- **Privacy** (D10): the archive stores your messages and Claude's replies, including anything you paste. The database is readable only by
  you (mode 600) and never leaves the Mac unless you copy it.
- **`UMEM_MANUAL`** works only if you add a PreCompact hook entry with matcher `manual` (G9/C13).
- Small items: a search query starting with `-` needs `--` before it (D17); live-session rows are not pruned (E9); times have no time zone
  (E12); one more prompt typed in a window that is about to close can clear its "ended" mark (E14).
