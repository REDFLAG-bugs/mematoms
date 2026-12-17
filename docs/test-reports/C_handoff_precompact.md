# Test report C: handoff / precompact / summarise / conversation / messages / claude_pid / open_terminal

Tester: agent C. Date: 2026-10-29. Code under test: `$S/src/umem.py` (copied into sandbox C, not changed).
`$S` = `/private/tmp/claude-502/-Users-example-LID/00000000-0000-0000-0000-000000000001/scratchpad/umem_sandbox`.

Every run went through `harness.py` (`hook C`, `py C`, `setup C`). Two driver scripts (`t02b_*.sh`, `t04_*.sh`, `t12_*.py`)
call only `harness.py`. Nothing was killed except processes the tests started themselves. The terminal and kill paths were
faked (fake `open_terminal`, fake `claude_pid`, fake `ps`, fake `Popen`); osascript was never run, real or stub, outside the faked calls.
Read-only looks outside the sandbox: `~/.claude/settings.json` (hook timeouts), real `hook.log` (empty),
real `decisions.md` headings, `git check-ignore` in `~/LID/codemix`, and `ps` for the real claude process name.

Re-run any test with: `python3 $S/harness.py py C $S/tests/C/<test>.py` (for `.sh` files: `sh <file>`; for t12: `python3 <file>`).

Guard at the end:

```
$ python3 $S/harness.py guard verify
guard OK: real files unchanged
```

## Summary table

| id | finding | severity | reproduced | test file |
|----|---------|----------|------------|-----------|
| C1 | Early handoff (`++` or context ≥ 90 %) runs the whole summary inside the prompt hook, which has a 10 s timeout. The summary needs about a minute. Result: no handoff, or a late handoff after the user has already moved on | high | yes (timeout emulated) | t12_early_handoff_10s_timeout.py |
| C2 | Fallback handoff keeps only the first paragraph of each message. Numbers, paths and constraints after a blank line are lost | high | yes | t05_summary_fail_empty_fallback.py |
| C3 | Any problem reading the transcript (missing key, missing file, no permission, a non-UTF-8 byte, a lone surrogate) or a non-UTF-8 decisions.md means no handoff at all. The user sees nothing; only hook.log has a line | medium | yes | t02_bad_transcripts.py, t02b_hook_nonutf8.sh, t06_decision_numbers.py |
| C4 | claude_pid() can pick the wrong process. A headless `claude -p` is skipped, so the walk goes on up to the interactive session that started it. `claude --print` is not skipped. A hook run by hand from a Claude Bash tool picks that session. Any `…/claude` path matches | medium | yes (fake ps chains) | t08_claude_pid_chains.py |
| C5 | The AppleScript string is built with `json.dumps` (ASCII only). Every non-ASCII character becomes `\uXXXX`, which is not an AppleScript escape. Every request-carrying handoff has “ ” in it | medium | partly (script text shown; AppleScript not run, per rules) | t10_open_terminal_quoting.py |
| C6 | Handoff file name clash: same second + same first 8 chars of session id, or no session_id (`unknown`). The second handoff overwrites the first; INDEX.md then lists two lines pointing at one file | medium | yes | t07_collisions.py |
| C7 | PROJECTS.md lost-update race. The file is read, truncated and rewritten with no lock; lines are lost when sessions write at the same moment | medium | yes | t07b_projects_md_race.py |
| C8 | User prompts sent with an image (content is a list of blocks) are dropped from the handoff input and from the archive | medium | yes | t13_messages_coverage.py |
| C9 | Full raw conversation (`raw/*.txt.xz`) and handoffs are written into `~/LID/codemix/docs/handoffs_auto`, inside a GitHub repo, and the folder is not git-ignored | medium (privacy) | yes (read-only git check) | – (command quoted below) |
| C10 | session_start reads only the first 1 MB of sessions.log. Once the log is bigger, "Recent sessions" shows OLD lines and a "[... truncated" line, not the newest | low (today 353 bytes) | yes | t11_files_growth.py |
| C11 | Decision-number drafting takes the LAST `### D<digits>` heading in file order: `D10a` last gives "after D10"; a newest-first file gives "after D1"; `## D7` and `###D8` are ignored | low (real file is fine today: D82) | yes | t06_decision_numbers.py |
| C12 | Time budget: claude -p may use 480 s of the 600 s PreCompact timeout. The transcript is parsed twice and compressed twice before that. 50 MB of pure text adds 50 s. Roughly 110 MB+ of pure text would pass 600 s, and the handoff is lost (it is written only at the end). The status line says "~1 min" | low | yes (481 s measured) | t03_huge_timing.py, t04_slow_480s_real.sh |
| C13 | `UMEM_MANUAL=1` does nothing with the installed settings (PreCompact matcher is `"auto"`). When it does fire, the reason still says "auto-compact". `trigger` missing or `"AUTO"` is silently skipped | low | yes | t01_precompact_trigger.py |
| C14 | Empty transcript still calls claude -p with an empty conversation and labels the result "claude -p". The fallback header says "check the drafted decisions", but the fallback has none | low | yes | t02_bad_transcripts.py, t04 output |
| C15 | The 6 s delayed kill does not check that the PID is still the same claude (PID reuse). If the session already closed, the kill is harmless | low | yes (on a dummy process the test owns) | t09_kill_schedule.py |
| C16 | `TERM_PROGRAM` is a known terminal but osascript is missing → exception after the handoff file is written → precompact prints no message | low | yes | t10_open_terminal_quoting.py |
| C17 | When a new window opens but claude_pid() finds nothing: the old session is marked ended in `live` but keeps running, and it is never killed | low | yes | t09_kill_schedule.py |

---

## C1. Early handoff cannot finish inside the 10 s prompt hook (high)

**What I did.** The `++` prompt makes `prompt()` call `handoff()`, which calls `summarise()` (claude -p, allowed 480 s). Read-only
`~/.claude/settings.json`: `UserPromptSubmit … "timeout": 10`, `PreCompact … "timeout": 600`. I ran `harness.py hook C prompt`
with `"prompt": "++ re-run the eval on GPU 0 and report RTF"` and the stub claude sleeping 25 s. After 10 s I killed it the two
ways a hook runner might: A) the whole process group, B) only the top process.

**What happened.**
```
A kill group: at the 10 s kill (handoff .md, raw .xz) = (0, 1); 32 s later = (0, 1)
B kill top only: at the 10 s kill (handoff .md, raw .xz) = (0, 1); 32 s later = (1, 1)
   hook.log: ["early001 claude -p rc=0 out=0 err=''", 'early001 LID code-switch ASR: handoff …']
```
In A, only the raw .xz is left, with no handoff and no INDEX line. In B, the python hook outlives the timeout and writes the handoff
about 25 s later. On a real Mac in Terminal/iTerm it would then open the new window and send `kill -TERM` to the session 6 s
after that, while the user is already typing in it. I could not check which of A or B Claude Code does.

**Why it matters.** The early handoff is the main feature for long tasks, and it practically never completes as designed. A
real `claude -p` summary of a long session takes far more than 10 s.

**How a user recovers today.** Use the auto-compact path, which has a 600 s budget, or write the handoff by hand. Look for a stray
`raw/*_<sid>.txt.xz` without a matching `AUTO_HANDOFF_*.md`. The full text is in it (`python3 -c "import lzma;print(lzma.open('<file>','rt').read())"`).

**Suggested fix.** In the prompt hook, write the raw text and block with a message right away, then hand the summary and window to a
detached background process (`start_new_session=True`), or move it to a hook with a long timeout. Or raise the UserPromptSubmit timeout
for this path.

## C2. Fallback handoff drops everything after the first blank line of a message (high)

**What I did.** I ran summarise() with stub `fail`, `empty` and `ok`, then ran the fallback on a one-exchange transcript whose
messages have paragraphs.

**What happened.**
```
stub=fail  method='mechanical fallback'  body=8004 chars; hook.log: "sum00001 claude -p rc=1 out=0 err='stub failure\n'"
stub=empty method='mechanical fallback'  body=8004 chars; hook.log: "sum00001 claude -p rc=0 out=0 err=''"
--- fallback for one multi-paragraph exchange:
## Last user prompts
- [2026-10-29T10:00] USER: Run the eval now.

## Last assistant replies (truncated)
[2026-10-29T10:00] ASSISTANT: Done.
[FAIL] fallback keeps 'GPU 0 only'
[FAIL] fallback keeps 'below 0.40'
[FAIL] fallback keeps '0.379'
[FAIL] fallback keeps '/ckpt/v4.nemo'
```
`summarise()` splits the joined text on `"\n\n"` and keeps only blocks that contain `"] USER: "` or `"] ASSISTANT: "`. That leaves
the first paragraph of each message. Assistant replies are mostly multi-paragraph, so the results, numbers and paths are lost.

**Why it matters.** The fallback is what the next session reads whenever claude -p fails, returns nothing or times out
(the 480 s case, C12). It looks complete but leaves out the important part.

**Recover today.** Open the raw text named in the handoff header (`conversation text …raw/<stamp>_<sid>.txt.xz`) or run
`umem.py show <sid>`. Both have the full messages.

**Suggested fix.** Build the fallback from `messages()` (the list of tuples), not from re-splitting the joined string. Keep the
last N messages whole, up to a character budget.

## C3. A bad transcript or decisions file means no handoff, and nobody is told (medium)

**What I did.** I ran precompact (trigger auto) with seven bad inputs, and once through the real hook entry point.

**What happened.**
```
key missing                    exception: KeyError('transcript_path')            handoff files: 0  raw files: 0
file missing                   exception: FileNotFoundError(2, …)                 handoff files: 0  raw files: 0
unreadable (chmod 000)         exception: PermissionError(13, …)                  handoff files: 0  raw files: 0
directory                      exception: IsADirectoryError(21, …)                handoff files: 0  raw files: 0
empty file                     exception: None                                    handoff files: 1  raw files: 1 (32 bytes)
non-UTF-8 byte in a tool line  exception: UnicodeDecodeError('utf-8', …)          handoff files: 0  raw files: 0
lone surrogate in user text    exception: UnicodeEncodeError('utf-8', …)          handoff files: 0  raw files: 1 (32 bytes, empty)
```
Through the hook (t02b): exit 0, empty stdout, and only
`precompact error: UnicodeDecodeError('utf-8', … 'invalid continuation byte')` in hook.log.
A non-UTF-8 byte in a **tool output** line (which messages() would skip anyway) is enough, because `open(…, encoding="utf-8")` is
strict. A non-UTF-8 `decisions.md` also kills the handoff after the raw file is written:
`handoff with latin-1 decisions.md: UnicodeDecodeError … left behind: handoffs 0 raw 1`.
Note: `context_usage()` reads the same file with `errors="ignore"`, so the context meter works while the handoff fails.

**Why it matters.** Context compacts anyway, so the work since the last handoff is summarised only by Claude's own compaction.
No systemMessage tells the user that the handoff failed.

**Recover today.** `grep "precompact error" ~/.claude/unified_memory/hook.log`. Then rebuild by hand from the transcript
(`umem.py show <sid>` if the prompt hook archived it earlier).

**Suggested fix.** Open with `errors="replace"`. Write the raw file with `errors="surrogatepass"` or replace. Read decisions with
`errors="replace"`. Wrap handoff() in precompact and print a `systemMessage` saying "handoff failed: <reason>, see hook.log".

## C4. claude_pid() can choose the wrong process (medium)

**What I did.** I faked `ps` and `os.getppid` with parent chains. Only the returned PID is printed. Read-only `ps` of the real
tree shows the interactive process is `claude -r` (PID 1831), parent of the Bash tool's `/bin/zsh -c source …shell-snapshots…`.

**What happened.**
```
1 normal: hook <- sh <- claude <- zsh <- login                       -> 200 'claude'
3 claude as versioned native binary                                  -> None None
4 headless 'claude -p' run from an interactive session's Bash tool   -> 300 'claude'
5 headless 'claude --print' (long flag)                              -> 200 'claude --print --model sonnet'
6 hook run by hand from a Claude session's Bash tool (testing)       -> 300 'claude --dangerously-skip-permissions'
7 non-claude process whose path ends in /claude                      -> 200 '/usr/bin/python3 /Users/u/bin/claude'
8 wrapper depth > 6                                                  -> None None
10 'claude -pc'                                                      -> 200 'claude -pc hi'
```
Case 4 is the dangerous one. A headless `claude -p` started from the user's session hits auto-compact or a `++` prompt. Its
TERM_PROGRAM is inherited from Terminal, so a window opens. The `-p` process is skipped, and the user's **interactive** session
(300) is the one that gets `kill -TERM`. Case 6 does the same when someone tests the hook by hand from Claude. Another user's process
cannot be reached: the walk only goes through the hook's own ancestors.

**Recover today.** Restart the killed session with `claude -r` and pick it. Set `UMEM_KILL=0` in the env of headless runs, or
`CLAUDE_UMEM_CHILD=1` (which turns the hooks off).

**Suggested fix.** Stop (return None) at the first claude-like ancestor, and refuse when that one is headless (`-p`/`--print`). Also do
nothing when stdin is not a TTY or `CLAUDE_CODE_ENTRYPOINT` says sdk/print. Match the executable name (`ps -o comm=`), not any path
that ends in `/claude`.

## C5. AppleScript string uses `\uXXXX` escapes (medium, partly reproduced)

**What I did.** I called open_terminal() with awkward roots and prompts and captured the osascript argument (osascript is faked).
I checked the shell layer by really running the command with `claude` replaced by `printf`.

**What happened.** Shell quoting is right in every case: spaces, `'`, `"`, `$HOME`, backticks, newlines, Tamil, all with
`shell-quoting-ok=True`. Real `/bin/sh` printed the exact prompt and changed into `…/we ird $HOME \`id\` it's`. There is no injection,
because json.dumps escapes `"` and `\`. But every non-ASCII character becomes a JSON `\u` escape:
```
root=plain   prompt=early handoff with request  rc=0 shell-quoting-ok=True non-AppleScript escapes=['u2014', 'u201c', 'u201d']
root=tamil   prompt=precompact default          rc=0 shell-quoting-ok=True non-AppleScript escapes=['u0b9f', 'u0ba4', 'u0bae', 'u0bbf']
do script "cd '/Users/u/My Projects/LID' && claude 'Continue ... previous session: “re-run eval; don'\"'\"'t touch GPU 1 — use $CUDA\\0”'"
```
AppleScript string literals know only `\"`, `\\`, `\n`, `\r` and `\t`. I did not run AppleScript (rule). The result is either a compile
error (osascript rc ≠ 0, so no window and the session is kept) or a prompt with literal `“` text. handoff() always wraps the
request in “ ”, so every early handoff hits this, as does any project path or name with Tamil or other non-ASCII text.

**Recover today.** If no window opened, start `claude` yourself in the project and paste "Read the handoff <path>".

**Suggested fix.** `json.dumps(cmd, ensure_ascii=False)`, or escape only `\` and `"` by hand. You can check it yourself with
`osascript -e 'return "a“b"'`.

## C6. Handoff file name clash (medium)

**What happened** (t07):
```
A) same session, two handoffs in the same second
  same path: True; files on disk: 1; INDEX lines: 2; db handoff rows: [('AUTO_HANDOFF_2026-10-29_014654_same0001.md', 'second', 'request B')]
B) two DIFFERENT sessions without session_id in the same second   -> same path: True; files on disk: 1 (…_unknown.md)
C) two different sessions whose ids share the first 8 chars        -> same path: True; files on disk: 1
```
The raw .xz is overwritten in the same way. In real use, A needs an early handoff and an auto-compact (or two `++`) to start in the
same second. They run in parallel because the stamp is taken before the slow summary. B happens to any caller that sends no session_id.

**Recover today.** The overwritten handoff is gone. Rebuild it from `umem.py show <sid>`.

**Suggested fix.** Add microseconds or a counter, or open with `O_EXCL` and retry. Use the full session id in the name.

## C7. PROJECTS.md loses lines when sessions write at the same time (medium)

**What happened** (t07b; touch_index() is called by handoff() and session_end()):
```
40 writers, empty file:   round 0: 14/40 … round 3: 3/40 … round 4: 2/40 project lines
3 writers, 50 old lines:  50 old kept, 51 lines (2 of the 3 new lines lost) — rounds with lost lines: 20/20
```
12 full parallel precompact hooks (t07 D) happened to lose nothing (12/12), so the window is real but narrow.

**Recover today.** Lost lines come back the next time each project's session ends or hands off.

**Suggested fix.** `fcntl.flock` around the read-modify-write, and write to a temp file then `os.replace`.

## C8. Prompts with an image are left out (medium)

**What happened** (t13): a user message whose content is `[image, text "…fix the LM weight to 0.3"]`:
```
synthetic: messages() returns [('2026-10-29T10:00:05', 'assistant', 'OK, LM weight set to 0.3.')]
[FAIL] image+text prompt kept
```
messages() keeps a user turn only when `content` is a string. Such prompts are also missing from the archive and search.

**Recover today.** The prompt is still in the original `.jsonl` transcript.

**Suggested fix.** For list content, join the `type == "text"` blocks that are not tool_result, and add `[image]` placeholders.

## C9. Raw conversations land inside a git repo (medium, privacy)

Read-only checks:
```
$ git -C ~/LID/codemix remote -v      -> origin https://github.com/REDFLAG-bugs/multilingual_codemix_indic_en.git
$ git check-ignore -v docs/handoffs_auto/raw/x.txt.xz docs/handoffs_auto/AUTO_HANDOFF_x.md ; echo rc=$?   -> rc=1 (not ignored)
```
The `auto_handoff_dir` from projects.json puts the full conversation text (every prompt and reply) and the handoffs into
`codemix/docs/handoffs_auto/`. A `git add -A` / `git add docs` would push them.

**Recover today.** Add `docs/handoffs_auto/raw/` to `.gitignore` (and the handoffs too, if they should stay private). If they were
already pushed, remove them from history.

**Suggested fix.** Keep `raw/` under `~/.claude/unified_memory/projects/<slug>/` always, and put only the handoff .md in the project.

## C10. sessions.log over 1 MB shows old sessions (low)

**What happened** (t11): 3,500 old lines + one newest line (1.25 MB). session_start's "Recent sessions" showed
`session old02886 … old02890` and then `[... truncated; full file: …]`, without the newest line, because `read(…, 10**6)`
keeps the first 1 MB. sessions.log and INDEX.md grow forever (2 lines per handoff). The real log is 353 bytes today, so this is
years away at the current rate.

**Recover today.** Trim the file: `tail -500 sessions.log > s && mv s sessions.log`.
**Suggested fix.** Read the tail (seek to end − 64 kB), and rotate the logs.

## C11. Decision-number drafting (low)

```
normal D1..D12                                -> 'continuing after D12;'
no D-numbers                                  -> 'continuing after D0;'
D10a after D11 (sub-decision appended last)   -> 'continuing after D10;'
newest-first file (D12 at top)                -> 'continuing after D1;'
D-numbers with 3 digits then 2                -> 'continuing after D99;'
headings '## D7' and '###D8' (no space)       -> 'continuing after D5;'
decisions.md missing                          -> 'continuing after D0;'
decisions.md not UTF-8                        -> EXCEPTION UnicodeDecodeError …
```
The real `~/LID/codemix/docs/decisions.md` is in order, with D82 last, and its 2 lettered headings are not last, so the output
is right today. **Recover:** renumber the drafted decisions when appending (the handoff already says "check").
**Fix:** take `max(int(n))` over `^#{2,3}\s*D(\d+)`.

## C12. Time budget around the 480 s / 600 s timeouts (low)

Full-length run (t04, stub claude sleeps 600 s, real 7 MB transcript):
```
hook wall time: 481 s (PreCompact timeout in settings: 600 s)
slow0480 claude -p failed: TimeoutExpired([...], 480)
slow0480 slowproj: handoff …AUTO_HANDOFF_2026-10-29_014603_slow0480.md (context full (auto-compact); mechanical fallback; 85892 chars)
```
So the 480 s timeout works and the fallback is written 119 s before the hook would be killed. Step timings (t03, stub instant):
```
real_session.jsonl 7.3 MB:  conversation 0.03 s (0.09 M chars); whole handoff 0.10 s
synthetic 50 MB (all text): conversation 0.14 s; raw .xz preset 9 25.09 s; archive() 24.80 s; whole handoff 50.42 s; peak RSS 904 MB
```
The transcript is parsed and LZMA-compressed twice (raw file + archive with PRESET_EXTREME). Real transcripts are mostly tool
output, so the text is small (7 MB → 86 k chars). The danger is only a session with more than about 110 MB of real conversation text.
Then the hook is killed before anything is written, because the .md is written last. The status message promises "~1 min" while
the worst case is 8 minutes. **Recover:** none needed today. **Fix:** write the fallback handoff first and overwrite it with the
summary; compress once (reuse the archive blob); use preset 6; set the claude timeout from the time left.

## C13. Trigger handling (low)

```
trigger='auto'    UMEM_MANUAL=None  -> handoffs=1
trigger='manual'  UMEM_MANUAL=None  -> handoffs=0 stdout=''
trigger=None      UMEM_MANUAL=None  -> handoffs=0
trigger='AUTO'    UMEM_MANUAL=None  -> handoffs=0
trigger='manual'  UMEM_MANUAL='1'   -> handoffs=1 (reason text still "context full (auto-compact)")
```
The installed PreCompact entry has `"matcher": "auto"`, so `UMEM_MANUAL=1` (documented in the docstring) never runs on `/compact`.
**Fix:** drop the matcher or the switch, and label the reason from the trigger.

## C14. Empty transcript and misleading header (low)

An empty transcript still produces `Reason: context full (auto-compact) (claude -p (sonnet))`. The model got only the instructions
and no conversation (a real model may invent content). Every handoff, including the fallback, says
"check the drafted decisions and append them", but the fallback has no drafted decisions. **Fix:** skip claude when `text` is empty,
and change the header for the fallback.

## C15. Delayed kill has no identity check (low)

```
('Popen (NOT run)', ['/bin/sh', '-c', 'sleep 6; kill -TERM 4242'], …)
dummy `sleep 60` (pid 13197) exit status after 6.0 s: -15 (-15 = killed by SIGTERM)
closed-session case: … kill: (13197) - No such process
```
Whatever owns the PID after 6 s gets SIGTERM. macOS hands out PIDs in sequence, so reuse within 6 s is very unlikely. If the user
closed the session first, the kill just fails harmlessly. **Fix:** check `ps -o lstart=,command= -p PID` before the kill, matching the
values recorded at scheduling time.

## C16. osascript missing (low)

`TERM_PROGRAM=Apple_Terminal` without osascript (Linux, or ssh with the variable forwarded):
`FileNotFoundError(2, "No such file or directory: 'osascript'") | handoff files written: 1`. The handoff is written, but precompact
prints no systemMessage. **Fix:** catch OSError in open_terminal() and return None.

## C17. Window opened but no PID found (low)

With fake `claude_pid() -> None` and a window opened: the hook prints `"continue": false … This session is ending.`,
`live.ended` is set, and no kill is scheduled. The old session stays open, but other sessions no longer see it as live. This is real for
deep wrappers (C4 case 8). **Fix:** only mark it ended when a kill is scheduled.

---

## What worked

- trigger `auto` writes a handoff; `manual`/missing are skipped as designed (t01).
- The 480 s claude timeout fires and the fallback is written in time: 481 s total vs the 600 s limit (t04).
- The stub `fail` and `empty` cases log a clear line (`claude -p rc=1 out=0 err='stub failure\n'`) and fall back (t05).
- `raw/*.txt.xz` decompresses to exactly `conversation()`: `[PASS] … 30120 bytes xz, 85892 chars` (t11).
- 12 parallel handoffs in 12 projects all wrote their files, with no sqlite errors (t07 D).
- Shell quoting in open_terminal() is correct for spaces, quotes, `$`, backticks, newlines and Tamil. There is no AppleScript string
  injection (t10). Unknown terminals (vscode, tmux, WezTerm, ghostty, Warp) return None and the session is kept.
- The kill path, when it fires, sets `live.ended`, logs `terminating claude pid 4242 in 6 s`, and runs detached (t09).
- Tamil/Hindi text goes to claude -p fine, even with `LC_ALL=C` (t14).
- The real 7 MB transcript takes 0.10 s to hand off (without the model call).

## Test files (`$S/tests/C/`)

common.py (helpers), t00_probe.py, t01_precompact_trigger.py, t02_bad_transcripts.py, t02b_hook_nonutf8.sh, t03_huge_timing.py,
t04_slow_480s_real.sh (~8 min), t05_summary_fail_empty_fallback.py, t06_decision_numbers.py, t07_collisions.py,
t07b_projects_md_race.py, t08_claude_pid_chains.py, t09_kill_schedule.py, t10_open_terminal_quoting.py, t11_files_growth.py,
t12_early_handoff_10s_timeout.py (driver, ~70 s), t13_messages_coverage.py, t14_locale_tamil.py.
Note: the real-process part of t08 printed `claude_pid() = None` under the harness (the process chain is not visible from inside
the harness run); the real chain above was read with plain `ps` from the shell.
