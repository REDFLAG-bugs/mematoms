# Agent G: settings and Claude Code integration

Scope: how `umem.py` fits into Claude Code. This covers the real `~/.claude/settings.json` hooks, the caveman plugin hooks, timeouts, failure isolation, latency, Python compatibility, the environment switches, and how to turn it all off.
Every run went through `harness.py` (sandbox G). Test scripts and their saved outputs are in `tests/G/`. Real files were only read, never changed (guard output at the end).

Where a statement depends on Claude Code behaviour that I could not run here (real `claude`, real timeouts), it is marked **(unverified)**.

## Summary table

| id | finding | severity | reproduced | test file |
|----|---------|----------|------------|-----------|
| G1 | The early handoff runs inside UserPromptSubmit, which has a 10 s timeout, but `claude -p` is allowed 480 s. In the timeout test the hook was killed, the prompt went through with no handoff, and the `claude -p` child kept running with no parent. A repeat prompt started a second child. | high | yes (simulated kill at 10 s) | t4_prompt_timeout_handoff.py |
| G2 | Subagent hand-backs ("Another Claude session sent a message: …") also go through UserPromptSubmit. They are long, so at 75 % context or more they start an early handoff. The subagent's text is then carried to the new session as "the user's request", and it replaces the session's task that other sessions see. | high | yes | t11_subagent_message_triggers.py |
| G3 | Deleting or moving `umem.py` makes every hook exit with code 2. Claude Code treats exit 2 as a **blocking** error: every prompt and every Edit/Write would be blocked. | high | yes (exit code); blocking effect from Claude Code docs | t13_missing_script_exit2.py |
| G4 | Duplicate grounding text in one prompt: a second prompt typed while Claude was still working was queued, and the hook ran again for it. It is not a duplicate registration. The two blocks are identical because no assistant reply came between them. | low (by design, confusing) | yes | t7_duplicate_grounding.py |
| G5 | The shared SQLite store uses `timeout=30` s, which is longer than every hook timeout (10/15/20 s). While another writer holds the lock, hooks are killed. SessionStart was killed at 20 s with no context; prompt and post-tool were killed at 10 s. | medium | yes | t6_db_lock.py |
| G6 | A prompt hook killed during `archive()` leaves that session with **zero** search rows: 7766 → 0 rows, while `sessions.n_msgs` still says 7766. | medium | yes | t8_killed_archive_loses_index.py |
| G7 | If the error logger cannot write (`hook.log` not writable, or HOME read-only), the exception escapes `main()`. The result is a traceback, exit code 1, and no context. | low | yes | t2b_log_unwritable.py, t2_failure_isolation.py |
| G8 | Some config mistakes silently turn off grounding / SessionStart context everywhere, with only a line in `hook.log`: `projects.json` being a list, `"projects": null`, an entry with no `root`, `handoff_at` as a string, `context_windows` as a list, or `UMEM_WINDOW=200k`. | medium | yes | t2_failure_isolation.py, t5_env_switches.py |
| G9 | `UMEM_MANUAL=1` can never take effect with the real settings: the PreCompact matcher is `"auto"`, so Claude Code never calls the hook for a manual `/compact`. | low | yes (code + settings) | t5_env_switches.py |
| G10 | `UMEM_PROMPT_GUARD=0` also hides the note "handoff written, but no new terminal window could be opened". That note is the only sign the user gets that a handoff happened. | low | yes | t5_env_switches.py |
| G11 | Caveman conflict: the handoff prompt itself says "Style: caveman-terse". Caveman also injects its ruleset into `claude -p` children and into subagents. `~/.claude/CLAUDE.md` says handoffs and documents follow the normal wording rules. | medium | yes (text); child behaviour (unverified) | t9_caveman_side_by_side.py |
| G12 | Each SessionStart injects about 11.9k chars from umem plus about 5.1k from caveman, about 17k in total. Claude Code may cap one hook's additionalContext at about 10k chars **(unverified)**. If it does, part of the handoff would be cut or moved to a file. | low | size measured; cap (unverified) | t10_sessionstart_size.py |
| G13 | Prompt-hook latency grows with conversation **text** (about 0.43 s per MB, because LZMA preset 9+extreme runs on every prompt). 25 MB of text goes past 10 s. The user's real transcripts hold ≤ 0.28 MB of text, so today it costs 0.1–0.4 s. | low | yes | t3_latency.py, t3b/t3c, t14 |
| G14 | Python and SQLite compatibility: fine. `/usr/bin/python3` is 3.9.6, SQLite 3.54.0, FTS5 `contentless_delete` works, and `umem.py` parses at 3.6–3.9. | (works) | yes | t1_settings_and_python.py |

---

## G1. The early handoff cannot finish inside the 10 s prompt timeout (high)

**What I did.** I ran the `prompt` hook with `++ please retrain the whole model end to end` (a forced handoff). The slow `claude` stub sleeps 40 s. I killed the hook at 10 s, which is what `settings.json` gives UserPromptSubmit, then repeated the prompt once.

**What happened** (`t4_output.txt`):
```
attempt 1: hook ran 10009 ms, killed at timeout=True, rc=-9, stdout=''
   prompt blocked? False  grounding sent? False
   `claude -p` stub processes still running after the hook died: 1
attempt 2: hook ran 10008 ms, killed at timeout=True, rc=-9, stdout=''
   `claude -p` stub processes still running after the hook died: 2
new AUTO_HANDOFF_*.md files: 0; raw conversation dumps written: 2
fast stub: 1529 ms rc=0 ...
```
**Why it matters.** A real `claude -p --model sonnet` call on up to 300 000 chars of conversation takes much longer than 10 s (this is reasoning; no real call was made). So in real use the "move to a new session" feature will almost always time out:
- no handoff file is written
- no new window opens
- the prompt is not blocked
- the grounding line is lost for that turn

When Claude Code cancels a hook it treats it as a non-blocking error and goes on. Whether it kills only the hook process or its whole process group is **(unverified)**. If only the hook process dies, as in my simulation, each `claude -p` child keeps running for up to 480 s. Its output goes nowhere, but it still uses quota.

At 90 % context or more, every prompt longer than 20 chars triggers again. Each one adds another child and another `raw/*.txt.xz` dump. Even with a fast stub the hook took 1.5 s.

**How a user recovers today.**
- Turn off early handoff: set `UMEM_EARLY_HANDOFF=0` in the environment before starting `claude`, or in `settings.json` `"env"`. Whether settings `env` reaches hook processes is **(unverified)**; exporting it in the shell is the safe route.
- Look for leftover children with `ps -axo pid,ppid,command | grep 'claude -p --no-session-persistence'` and stop the ones whose parent PID is 1.

**Suggested fix.** Do not call `claude -p` inside UserPromptSubmit. Instead:
1. write the raw dump
2. start the summary as a detached background process (`start_new_session=True`, with its own log)
3. return at once with `decision: block` and a reason that says the handoff is being written

Or raise this hook's timeout to above 480 s. That would freeze the prompt for minutes, so it is not recommended. Also add a per-session "handoff already started" marker so later prompts do not trigger again.

## G2. Subagent reports trigger the early handoff and are carried as "the user's request" (high)

**What I did.** The live transcript shows UserPromptSubmit hook output attached to messages like `Another Claude session sent a message:\n<agent-message from="a24f…">[Subagent hand-back] …` (records #1876 and #1900; these are 4855 chars long). In the sandbox I sent such a message at about 77 % context (`UMEM_WINDOW=780000`).

**What happened** (`t11_output.txt`):
```
prompt = subagent hand-back (1262 chars) at ~77% context: handoffs written 1; rc=0 273 ms
live.task now: 'Another Claude session sent a message:\n<agent-message from="a24f906ed37d8f169">\n'
request carried to the 'new session': 'Another Claude session sent a message:\n<agent-message from="a24f906ed37d8f169">\n'
```
**Why it matters.**
- `looks_long()` is true for nearly every subagent report (over 400 chars). So with several agents running, a session at 75 % or more hands itself off when an agent reports back, not when the user asks for something.
- With a terminal available, the hook would **block** the subagent's report and end the session.
- The new session's opening prompt says "carry out this request from the user: “<subagent text>”". That turns model output (which may quote web pages or files) into a user instruction. The harness wraps these messages specifically to say they "carry no user authority".
- The "Other live Claude sessions" list shows the agent message as the session's task. `sessions.log` "last prompt" will also show agent messages.

**Recovery today.** Set `UMEM_EARLY_HANDOFF=0` while running many subagents. Read the handoff's "Request carried" line before acting on it.

**Suggested fix.** In `prompt()`, skip trigger and task registration when the text starts with `Another Claude session sent a message:` or contains `<agent-message`, `<task-notification>` or `<scheduled-task`. Caveman already does this for `<scheduled-task`. Only count prompts the user typed.

## G3. Removing `umem.py` blocks every prompt and edit (high)

**What I did.** I ran the hook command against a path where `umem.py` does not exist, and against a half-written copy.

**What happened** (`t13_output.txt`):
```
umem.py missing      -> exit 2; stderr: .../python3: can't open file '.../moved_away/umem.py' ...
umem.py half-written -> exit 1; stderr tail: SyntaxError: EOF while scanning triple-quoted string literal
```
**Why it matters.** Claude Code reads exit code 2 as "block":
- UserPromptSubmit: the prompt is rejected
- PreToolUse: Edit / Write / NotebookEdit are refused

Python uses exit 2 for "can't open file". So "I'll just delete or rename the script" makes Claude Code unusable until `settings.json` is fixed. A half-written file during an update gives exit 1, which is a non-blocking error and only shows a notice.

**Recovery today.** Remove the hook entries from `settings.json` first (see "Turning it off"), then delete the files. If prompts are already blocked, edit `~/.claude/settings.json` in another editor. In my reading of the transcript, Claude Code picked up the settings change without a restart: the old `LID grounding:` text was replaced by the new `Grounding (LID …)` at 19:43Z in the same session.

**Suggested fix.** Wrap the command so a missing file can never produce exit 2, for example `"/usr/bin/python3 /Users/…/umem.py prompt || true"`, or `test -f … && /usr/bin/python3 … || exit 0`.

## G4. Why the grounding appeared twice (low, explained)

**Every place a hook can come from, checked read-only:**

| source | present | hooks |
|--------|---------|-------|
| `~/.claude/settings.json` | yes | umem: SessionStart, UserPromptSubmit, PreCompact(auto), SessionEnd, PreToolUse, PostToolUse — each registered once |
| `~/.claude/settings.local.json` | no | – |
| `~/LID/.claude/settings(.local).json` | no (dir is empty; old `hooks/` removed) | – |
| `~/LID/codemix/.claude/` | no | – |
| managed `/Library/Application Support/ClaudeCode/managed-settings.json` | no | – |
| `~/.claude/remote-settings.json` | `{}` | – |
| plugin caveman 4.0.1 | enabled | SessionStart, SubagentStart, UserPromptSubmit, SessionEnd (node) |
| plugin frontend-design | enabled | no hooks in the listing |
| CLAUDE.md files | – | cannot register hooks; only text |

`t1_output.txt`: `UserPromptSubmit registrations: 2 (1 umem, 1 caveman)`. Caveman never writes "Grounding".

**Cause, from the live transcript** (`t7_output.txt`):
```
#1740 20:04:51 hook context (1 block): 'Grounding (LID code-switch ASR): …' '597k / 1000k (60%).' <- prompt 'create proper document ( simple english ) -- and p'
#1745 20:05:08 queue enqueue  'ask questions where needed.'
#1751 20:05:08 hook context (1 block): 'Grounding (LID code-switch ASR): …' '597k / 1000k (60%).' <- prompt 'ask questions where needed.'
API request blobs containing 2+ grounding blocks: 1
```
The user sent "ask questions where needed." 17 s after the first prompt, while Claude was still working. Claude Code queued it and ran UserPromptSubmit for it as well, then sent both prompts with their hook blocks in one request.

The meter shows the same number twice because `context_usage()` reads the last assistant `usage` record, and no assistant turn came in between. The sandbox gives the same result: "first grounding line identical: True".

Older entries show the earlier hook (`LID grounding: …`, from `~/LID/.claude/hooks/lid_prompt_guard.py`, see `settings.json.bak_2026-10-29_umem`). It was correctly replaced and is not running any more.

**Recovery.** Nothing is broken. To cut repetition, set `UMEM_PROMPT_GUARD=0` (see G10 for its side effect).

**Suggested fix.** Skip the grounding block when this session already got one within the last N seconds or with the same meter value. A tiny per-session state file would do.

## G5. The shared DB lock outlasts the hook timeouts (medium)

**What I did.** I held `BEGIN EXCLUSIVE` on the sandbox `conversations.db` for 25 s and ran each hook with its real timeout.

**What happened** (`t6_output.txt`):
```
session-start    20008 ms  limit 20 s  KILLED AT TIMEOUT  rc=-9  context out: False
prompt           10004 ms  limit 10 s  KILLED AT TIMEOUT  rc=-9  context out: False
post-tool        10004 ms  limit 10 s  KILLED AT TIMEOUT  rc=-9  context out: False
```
**Why it matters.** Several things can hold the lock: `ingest-all` (optimize + VACUUM), another session archiving a long text, or the web UI. While they do, every session's hooks wait on `sqlite3.connect(..., timeout=30)`. A new session then starts with no handoff injected, and prompts lose grounding. The register step comes before the context is built, so the context is lost too, not just the bookkeeping.

**Recovery.** Wait, or stop the process holding the DB. Do not run `ingest-all` while sessions are open.

**Suggested fix.**
- Use `timeout=2` in hooks and a longer one for the CLI.
- Build and print the context before any DB write.
- Use WAL mode (`PRAGMA journal_mode=WAL`) so readers are not blocked.

## G6. A killed archive wipes the session's search index (medium)

**What happened** (`t8_output.txt`, 25 MB text-heavy transcript):
```
full archive via session-end: 11680 ms; idx rows, convo rows, sessions.n_msgs = (7766, 1, (7766,))
prompt hook killed at 10 s: True; idx rows, convo rows, sessions.n_msgs = (0, 1, (7766,))
```
`archive()` commits the DELETE of old index rows in one transaction, then runs LZMA, then INSERTs in a second transaction. A kill in between (timeout, Ctrl-C, Claude Code exiting during SessionEnd) leaves the session unsearchable, while `sessions` still reports its messages.

**Recovery.** `umem.py ingest-all` rebuilds every session. Run it with no sessions open, because of G5.

**Suggested fix.** Compress first, then do the delete and the insert in one transaction. Skip re-archiving when the transcript's size or mtime has not changed since the last archive.

## G7. The error logger can itself crash the hook (low)

**What happened** (`t2b_output.txt`, with `hook.log`, the DB and the store directory all read-only):
```
[prompt] rc=1 ... PermissionError: [Errno 13] Permission denied: '.../unified_memory/hook.log'
   stdout is valid hook output? False | traceback in stderr? True
```
With HOME read-only (`t2_output.txt`), session-start, prompt, session-end, pre-tool and post-tool all exited 1 with a traceback.

These are exit-1 cases: Claude Code shows a non-blocking hook error and continues. Everything else I tried (empty, invalid, list, null or wrong-typed stdin; unknown event; missing cwd; a directory or binary file as transcript; lone surrogates; read-only DB with a writable `hook.log`) exited 0 with nothing on stdout, or with valid JSON on stdout. That is 70 of 75 cases.

**Recovery.** Fix the permissions or free disk space under `~/.claude/unified_memory/`.

**Suggested fix.** Make `log()` swallow its own `OSError`. Wrap `main()` in a final `try/except BaseException: pass` and always `sys.exit(0)`.

## G8. Some config mistakes silently disable the hooks (medium)

**What happened** (`t2_output.txt`):
```
projects.json=list:                  session-start context? False; prompt grounding? False
projects.json=entry-without-root:    session-start context? False; prompt grounding? False
projects.json=projects-null:         session-start context? False; prompt grounding? False
projects.json=handoff_at-string:     session-start context? True;  prompt grounding? False
projects.json=context_windows-list:  session-start context? True;  prompt grounding? False
UMEM_WINDOW=abc: grounding printed? False
```
A missing or unparseable `projects.json` is handled well: it falls back to the git root or cwd. A file that is valid JSON but has the wrong shape kills every hook in **every** directory. The only trace is a line like `prompt error: TypeError("'NoneType' object is not iterable")` in `hook.log`, which nobody reads.

**Recovery.** Check `~/.claude/unified_memory/hook.log`. Validate `projects.json` against the fixture shape.

**Suggested fix.** Validate the config once and fall back to defaults per key. Add a `umem.py doctor` command. Print a one-line `systemMessage` when the config is invalid.

## G9. `UMEM_MANUAL` has no effect with the real settings (low)

The code is correct ("UMEM_MANUAL=1 handles manual /compact (when the hook is called)": PASS). But `settings.json` registers PreCompact with `"matcher": "auto"`, so Claude Code never runs the hook for a manual `/compact` (`t5_output.txt`: `UMEM_MANUAL reachable with real settings: FAIL`).

**Fix.** Either drop the matcher (the script already filters on `trigger`), or remove `UMEM_MANUAL` from the docstring.

## G10. `UMEM_PROMPT_GUARD=0` also hides the handoff notice (low)

`prompt()` returns before printing anything when the guard is off. That includes the note "handoff written … but no new terminal window could be opened" (`t5`: FAIL). With the guard off, a handoff happens silently.

**Fix.** Print the note even when the grounding text is off.

## G11. Caveman and handoff / document wording (medium)

**What I did.** I ran caveman's own hooks (read-only plugin copy, sandbox `CLAUDE_CONFIG_DIR`) next to umem (`t9_output.txt`):
```
SessionStart: caveman rc=0 133 ms, 5149 chars | umem rc=0 129 ms, 4550 chars | total 9699 chars
prompt 'write the handoff document for the team in plain English': caveman adds 409 chars | umem adds 1557 chars
  caveman: CAVEMAN MODE ACTIVE (caveman). Respond terse like smart caveman. ... Answer only what was asked: no unrequested background, lists, examples, walkthroughs ...
prompt 'normal mode please': caveman adds 0 chars          <- the switch-off works
umem summariser prompt style line: ['Style: caveman-terse. Drop articles, filler and pleasantries; ...']
```
- **No output conflict.** Each hook prints its own JSON. Claude Code runs the hooks of one event in parallel and adds every hook's `additionalContext`. The order between umem and caveman is **(unverified)**, and caveman's comment says it wants to be last. Both exit 0 and are fast (caveman 40–130 ms, umem 100–170 ms).
- **Wording conflict:**
  - `umem.PROMPT` explicitly asks for "caveman-terse" handoffs.
  - The `claude -p` child loads user plugins, so caveman's SessionStart ruleset is probably injected there too **(unverified)**. `CLAUDE_UMEM_CHILD=1` only switches off umem, not caveman.
  - Caveman's SubagentStart makes every subagent terse, including agents asked to write documents or reports.
  - `~/.claude/CLAUDE.md` says "Documents, handoffs and pages for the user still follow the normal wording rules", and the user's memory asks for clean, aligned, plain-English documents.
- **Smaller tension:**
  - Caveman says "no unrequested background … walkthroughs", while umem says "Explain runs before starting them", and the user's rule is "explain before running".
  - Caveman lets "multi-step order" use normal prose, so explanations of runs probably survive, but the two instructions pull in different directions.
- **Order in a session:** SessionStart (umem + caveman) → each prompt (umem grounding + caveman reminder) → SubagentStart (caveman only) → SessionEnd (umem archive, 15 s; caveman stats, 5 s).

**Recovery.** Say "normal mode" / "stop caveman" in sessions that write documents. For handoffs, edit the summary afterwards.

**Suggested fix.** Remove "caveman-terse" from `PROMPT`, or make it a setting in `projects.json`. Start the child with caveman off (for example a `.caveman.json` with `defaultMode: "off"` in `BASE`, which caveman honours per directory (#634), since the child runs with `cwd=BASE`).

## G12. Size of the SessionStart context (low, partly unverified)

With the real LID handoff, decisions and MEMORY.md copied into the sandbox (`t10_output.txt`):
```
umem SessionStart additionalContext: 11860 chars (121 ms)
with caveman (~5149 chars from t9): ~17009 chars injected at every session start
```
umem allows up to 30 000 chars. If Claude Code limits one hook's `additionalContext` (I recall about 10 000 chars, with the rest saved to a file: **unverified**), the end of the handoff and the decisions list would not reach the model directly.

SessionStart also runs on `resume`, `clear` and `compact`. umem ignores `source`, so the same block is injected again after every compaction.

**Fix.** Keep the injected block under 10k: point to the handoff path and inject only its section 5 (open items). Check `source` and skip the repeat after `compact`.

## G13. Latency (low for this user)

`t3_output.txt` (sandbox, each run as a separate process, like Claude Code):
```
7 MB   session-start 104 ms | prompt 165 ms | pre-tool 101 ms | post-tool 102 ms | session-end 182 ms | precompact 217 ms
50 MB  session-start 103 ms | prompt 379 ms | pre-tool 101 ms | post-tool 102 ms | session-end 570 ms | precompact 660 ms
```
(The 50 MB file is the fixture repeated 7 times and is mostly tool output. Precompact used the fast stub; the real cost is the `claude -p` call.)

Text-heavy transcripts (`t3b`, `t3c`):
```
2 MB 723 ms | 5 MB 1969 ms | 10 MB 4298 ms | 25 MB 10010 ms KILLED AT TIMEOUT
```
The real transcripts (`t14_output.txt`): the largest file is 45.4 MB but holds only 0.15 MB of text, and the most text in any file is 0.28 MB. So today the prompt hook adds about 0.1–0.4 s per prompt, and Python startup (about 100 ms) is most of it.

Re-archiving the whole session on every prompt is still wasted work. **Fix:** archive only when the transcript changed since the last archive, or only from SessionEnd / PreCompact.

## G14. Python / SQLite compatibility (works)

`t1_output.txt`:
```
/usr/bin/python3: python 3.9.6, sqlite 3.54.0 (contentless_delete needs >= 3.43)
umem.py parses with feature_version 3.6 … 3.9: yes
FTS5 contentless_delete: works
```
The harness interpreter is the same Python 3.9.6. All runs above used it, so the code really runs on 3.9.

Two notes:
- `claude` and `node` exist only under `~/.nvm/…/bin`. If Claude Code is started with a PATH that lacks nvm, the summary falls back cleanly: `t12`: `Reason: context full (auto-compact) (mechanical fallback)`; `hook.log`: `claude -p failed: FileNotFoundError`. Caveman's hooks exit 0 silently (`command -v node || exit 0`).
- Hooks run Python without `-I`, so a `PYTHONPATH` in the user's environment could shadow stdlib modules. Low risk.

## Environment switches (`t5_output.txt`)

| switch | documented | works |
|--------|-----------|-------|
| `UMEM_OFF=1` | yes | PASS: all six events silent, no DB rows, no handoff; CLI still works |
| `UMEM_EARLY_HANDOFF=0` | yes | PASS (`++` ignored, grounding kept) |
| `UMEM_WINDOW=<tokens>` | yes | PASS (`600k / 1000k (60%)` vs `600k / 200k (300%)`); a bad value such as `200k` silently drops grounding (G8) |
| `UMEM_PROMPT_GUARD=0` | yes | PASS, but also hides the handoff note (G10) |
| `UMEM_DRYRUN=1` | yes | PASS (`[dry run] auto handoff written: …`) |
| `UMEM_MANUAL=1` | yes | code PASS, unreachable with real settings (G9) |
| `UMEM_NEW_SESSION=1/0` | yes | PASS, tested in-process with recorders: `opened=0, actions=[open_terminal]` / `opened=None, actions=[]` |
| `UMEM_KILL=1/0` | yes | PASS, recorder showed `['/bin/sh', '-c', 'sleep 6; kill -TERM 424242']` only when NEW_SESSION=1 and KILL=1. Not run for real: in the sandbox, `claude_pid()` finds the **real** Claude process running the tests (pid 1831, `claude -r`), so the harness forcing `UMEM_KILL=0` is essential. |

How to set them:
- `export UMEM_…=…` in the shell before `claude`. Hooks inherit Claude Code's environment.
- Or the `"env"` block of `settings.json`. That this reaches hook processes is **(unverified)**.

They are read on every hook run, so a shell export only affects sessions started from that shell.

## Turning it off / recovery

From fastest to most complete:
1. **One session:** start it with `UMEM_OFF=1 claude`. Every umem hook returns at once. Caveman is unaffected.
2. **Early handoff only:** `UMEM_EARLY_HANDOFF=0`.
3. **All hooks, including caveman:** add `"disableAllHooks": true` to `~/.claude/settings.json`. Whether it also covers plugin hooks is **(unverified)**; `/plugin disable caveman` turns caveman off separately.
4. **Remove umem for good:** delete the six umem entries under `"hooks"` in `~/.claude/settings.json`: SessionStart, UserPromptSubmit, PreCompact, SessionEnd, PreToolUse, PostToolUse. Check them with `/hooks`. Only **after** that, remove `~/.claude/hooks/umem/` (G3: removing the script first blocks every prompt).
   - Do **not** restore `settings.json.bak_2026-10-29_umem` or `_umem2` wholesale. Both are older than the caveman plugin entries and other edits (diff checked); `_umem` also points at the removed `~/LID/.claude/hooks/lid_*.py`, which would then exit 2 (G3).
5. **Stop leftovers:**
   - the web server: `pkill -f umem_web.py` (port 8791)
   - stray summaries: `ps -axo pid,ppid,command | grep 'claude -p --no-session-persistence'`
   - pending `sleep 6; kill -TERM <pid>` shells

**Data left behind:**
- `~/.claude/unified_memory/` (`conversations.db`, `hook.log`, `web.log`, `projects.json`, `PROJECTS.md`, `projects/<slug>/{handoffs,raw,sessions.log,notes.md}`)
- `~/LID/codemix/docs/handoffs_auto/` (`AUTO_HANDOFF_*.md`, `INDEX.md`, `raw/*.txt.xz`)
- the "Unified memory" section of `~/.claude/CLAUDE.md` and the "Hooks" section of `~/LID/CLAUDE.md`. These keep telling the model that hooks exist, so edit them too.
- caveman's own `~/.claude/.caveman-*` files.

## What worked
- Valid JSON. Every command path exists. Each umem hook is registered once and uses absolute `/usr/bin/python3`, so it does not depend on PATH.
- 70 of 75 bad-input cases exit 0 with nothing on stdout, or with valid JSON on stdout. That includes bad, empty, list, null and wrong-typed stdin, an unknown event, missing `projects.json`, invalid JSON in `projects.json`, a read-only DB, a binary transcript and lone surrogates.
- `UMEM_OFF`, `UMEM_EARLY_HANDOFF`, `UMEM_WINDOW`, `UMEM_DRYRUN`, `UMEM_NEW_SESSION` and `UMEM_KILL` behave as documented.
- Normal latency is about 0.1–0.4 s per prompt on the user's real transcript sizes, far below the timeouts.
- Falls back cleanly to the mechanical summary when `claude` is missing.
- Caveman and umem hooks do not break each other's JSON. Caveman's "normal mode" switch-off works per session.
- The old LID hooks were fully replaced; nothing in `~/LID/.claude` registers hooks now.

## Guard
```
$ python3 harness.py guard verify
guard OK: real files unchanged
```
(Last run after all tests. The sandbox `work/` folder holds about 90 MB of synthetic transcripts made by t3/t3b/t3c, which can be deleted.)
