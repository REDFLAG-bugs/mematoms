# Agent B: context meter and early handoff (UserPromptSubmit hook)

Area: `context_usage()`, `window_for()`, `LONG` / `looks_long()`, `prompt()`, `handoff()`, `summarise()` as called from `prompt()`, and `open_terminal()` quoting.
Sandbox: `$S/agents/B`. Tests: `$S/tests/B/` (run each with `python3 $S/harness.py py B $S/tests/B/<file>`; `run_hook_cases.sh` goes through `harness.py hook`).
`$S` = `/private/tmp/claude-502/-Users-example-LID/00000000-0000-0000-0000-000000000001/scratchpad/umem_sandbox`.
The real `~/.claude/settings.json` was only read. The `guard verify` output is at the end.

## Summary table

| id | finding | severity | reproduced | test file |
|----|---------|----------|------------|-----------|
| B1 | The early handoff cannot finish inside the 10 s UserPromptSubmit timeout. The hook is killed, no handoff is written, `claude -p` keeps running as an orphan, and the next prompt starts the same thing again | high | yes (timeout simulated at 10 s) | t06_hook_timeout.py |
| B2 | When no window can be opened (VS Code, ssh, tmux, Ghostty, Warp…), every prompt above the threshold writes a full new handoff and makes a new `claude -p` call | high | yes | t05_repeat_trigger.py |
| B3 | When no window opens, the prompt is not blocked, so the old session carries out the request. The handoff still says "carry this out first", and the next new session is given the same request again (a training launch or commit could run twice) | high | yes | t09_request_replayed.py |
| B4 | AppleScript gets a JSON-escaped string (`“`, `எ`, `\ud83d`, `\f`). Every request-carrying handoff contains `“` because the request is wrapped in curly quotes | medium (high if osascript rejects it) | script text yes; osascript effect inferred, not run | t07_new_session_branch.py |
| B5 | A `<synthetic>` assistant record with zero usage (API error, interrupt) resets the meter to 0k / 200k | medium | yes | t01 (case 9), run_hook_cases.sh |
| B6 | Right after `/compact`, the meter still reads the pre-compact usage (950k), so the first prompt triggers an early handoff | medium | yes | t01 (case 10) |
| B7 | A JSON `null` in a usage field crashes the whole prompt hook: no meter, no grounding note, no other-session note | medium | yes, through the real hook | t01 (case 7), run_hook_cases.sh |
| B8 | If the transcript carries a provider model id (Bedrock `us.anthropic…`, ARN, `anthropic/…`, or different capitalisation), the window falls back to the 200k default. At a real 19 % the hook says 95 % and hands off | medium | yes (assumes the transcript stores that id) | t02_window_for.py |
| B9 | `UMEM_WINDOW=1M` / `1e6`, or a non-integer window in projects.json, crashes the prompt hook | low | yes | t02_window_for.py |
| B10 | A huge last line (a tool result over 3 MB) pushes the last usage record out of the 3 MB tail, and the meter reads 0 | low | yes | t01 (case 4) |
| B11 | Sidechain (subagent) records are not skipped. A 12k subagent record after a 900k main record makes the meter read 12k | low (newer Claude Code writes subagents to separate files) | yes | t01 (case 5) |
| B12 | `looks_long()` misfires on short everyday prompts (4 of 7) and misses real long tasks (6 of 7), including every Tamil / Hindi task | medium | yes | t04_looks_long.py |
| B13 | At or above 90 %, any prompt over 20 characters triggers, including "yes go ahead and do that now", "/compact keep the WER numbers…" and "/model …" | low/medium | yes in the hook; whether Claude Code sends slash commands to this hook is not verified | t03_thresholds.py |
| B14 | `++` problems: `++` alone writes a handoff with no request; a prompt starting with `++c++…` (about C++) is taken as forced; with `UMEM_EARLY_HANDOFF=0`, `++` reaches Claude unstripped | low | yes | t03, t10 |
| B15 | Two handoffs of one session in the same second share a file name, so the first handoff (and its raw .xz) is silently overwritten | low | yes | t05_repeat_trigger.py |
| B16 | `UMEM_PROMPT_GUARD=0` together with a trigger writes a handoff and prints nothing, so neither the user nor the session is told | low | yes | t10_switches.py |
| B17 | Smaller points: 89.9999 % is shown as "90%" without triggering; the summary prompt says the window "just filled" even for a `++` handoff at 1 %; a 120 kB request becomes a single 122 k-character shell argument | low | yes | t03, t08 |

## Findings

### B1. The early handoff cannot finish inside the 10 s hook timeout (high)
- **What I did:** The real `settings.json` gives `UserPromptSubmit` `"timeout": 10`, while `summarise()` waits up to `timeout=480` for `claude -p`. In t06 I ran the real hook on the real 7 MB transcript with `++ evaluate the v4 checkpoint on all test sets`, using a stub `claude` that takes 30 s. At 10 s I sent SIGTERM to the hook process only, as a hook runner does at its timeout.
- **What happened:**
  ```
  B(claude -p takes  3 s): hook ran 3.3s killed_at_10s=False; new AUTO_HANDOFF=1 new raw.xz=1
  B(claude -p takes 30 s): hook ran 10.0s killed_at_10s=True; new AUTO_HANDOFF=0 new raw.xz=1; output=''
     still running after the hook was killed (orphans): ['5793     1 /bin/sh .../agents/B/bin/claude -p --no-session-persistence --model sonnet ...', '5796  5793 sleep 30']
  ```
  The `raw/*.txt.xz` file had been written, but no AUTO_HANDOFF, no INDEX line, no block and no note. The `claude -p` child was re-parented to PID 1 and kept running. A plain prompt without a trigger takes 0.17 s on the same transcript, so the ordinary meter path is fine.
- **Why it matters:** A real summary of up to 300k characters with sonnet takes tens of seconds, so with the shipped settings the early handoff (the 90 %, 75 %+long and `++` paths) likely never completes in real use. Each triggering prompt leaves an orphan `claude -p` that uses tokens and RAM, plus an orphan raw .xz. B2 makes this repeat on every prompt. This is inferred: I could not test whether Claude Code kills the hook's whole process group. If it does, there is no orphan, but there is still no handoff.
- **How a user recovers today:** Set `UMEM_EARLY_HANDOFF=0`, or raise the UserPromptSubmit timeout to about 600 s (PreCompact already uses 600). Then kill stray `claude -p --no-session-persistence` processes (`pgrep -fl "claude -p --no-session-persistence"`) and delete orphan `handoffs_auto/raw/*.xz` files that have no matching AUTO_HANDOFF.
- **Suggested fix:** Do not summarise inside the prompt hook. Write the raw text plus a mechanical handoff right away (under 1 s), then start the summary in a detached background process that rewrites the file, and return within the timeout. Alternatively, raise this hook's timeout and show a `statusMessage` as PreCompact does.

### B2. Every prompt above the threshold writes a new handoff when no window opens (high)
- **What I did:** In t05 I set `TERM_PROGRAM=vscode` (any terminal other than Apple Terminal or iTerm makes `open_terminal()` return None, and nothing is spawned). I then sent 3 short prompts to one session at 92 %.
- **What happened:**
  ```
  [FAIL] 3 prompts in one session at 92% should give at most 1 handoff :: 3 new AUTO_HANDOFF files, 3 new raw .xz, 3 claude -p calls
  - 2026-10-29_014357 session repeat00 — `AUTO_HANDOFF_2026-10-29_014357_repeat00.md` (early handoff (context 920k / 1000k (92%)); ...
  - 2026-10-29_014358 session repeat00 — ...
  - 2026-10-29_014359 session repeat00 — ...
  ```
- **Why it matters:** Each remaining prompt in that session costs a summary call (and with B1, an orphan process). It also fills `handoffs_auto/`, INDEX.md, sessions.log and the handoffs table. The newest handoff then wins at SessionStart, even if it was written in the middle of an unrelated follow-up question.
- **How a user recovers today:** Start a new session by hand, or set `UMEM_EARLY_HANDOFF=0` for that session, then delete the extra AUTO_HANDOFF files and INDEX lines.
- **Suggested fix:** Record "handed off at <usage>" per session (for example in the `live` or `handoffs` table). Do not trigger again for that session unless usage has grown by about 5 points or the user typed `++`.

### B3. The request can run twice: once in the old session, once in the next (high)
- **What I did:** In t09, with no window, I sent the prompt "Launch the v5 training run on GPU 1 with the cleaned Vaani labels and push the config" at 93 %. Then I ran SessionStart for a new session in the same project.
- **What happened:** The prompt hook did not block (`decision: none`), so the old session goes ahead with the request. The handoff says `**Request carried to the new session:** “Launch the v5 training run…”`. SessionStart injects that handoff as the "Newer automatic handoff", and the summary prompt asks for "The user's NEW request, which the next session will carry out first".
  ```
  [FAIL] a later new session should not be told to carry out a request the old session already handled :: **Request carried to the new session:** “Launch the v5 training run on GPU 1 …”
  ```
- **Why it matters:** The next session can launch the same training a second time, or commit or push twice. On gpu-host, a second training job next to the first is exactly the RAM out-of-memory case in the user's notes.
- **How a user recovers today:** Before saying "go" in the new session, read the newest AUTO_HANDOFF and delete or ignore its "Request carried" line. Check `ps` / `nvidia-smi` for an already running job.
- **Suggested fix:** When `opened != 0`, write the handoff without the request (or mark it "request was handled by the old session"). Only carry the request when the prompt is actually blocked.

### B4. AppleScript receives JSON escapes (medium; effect inferred)
- **What I did:** In t07 I called the real `open_terminal()` with `TERM_PROGRAM` set to Apple_Terminal and to iTerm.app, with `subprocess.run` faked so nothing was executed. I tried hostile and non-English requests.
- **What happened:** Shell quoting is safe. `shlex.split` of the command gives exactly `cd <root> && claude <text>` for `it's done; rm -rf ~ #`, `$(touch /tmp/pwn) \`id\``, newlines and so on (`shell-safe=True` in all 12 cases). However, `json.dumps` turns every non-ASCII character into `\uXXXX`, which is not an AppleScript string escape (AppleScript knows `\" \\ \n \r \t`):
  ```
  do script "cd /r && claude 'Continue ... எல்லா'"
  ...previous session: “Please refactor the decoder; then benchmark all checkpoints”'"
  ```
  The `“` appears even for a plain-ASCII request, because `handoff()` wraps the request in curly quotes. The emoji case gives `🚀`, and form feed gives `\f`.
- **Why it matters:** Not run (osascript is forbidden here). Either AppleScript rejects the script, in which case rc ≠ 0, no window opens and B2/B3 apply, or it passes the backslashes through, in which case the new session receives `“…எ…` instead of the user's Tamil or Hindi text. Either way, the early handoff with a request is degraded on both supported terminals.
- **How a user recovers today:** Read the handoff file, which holds the correct UTF-8 request, and paste the request into the new window.
- **Suggested fix:** Escape for AppleScript yourself: replace `\` with `\\` and `"` with `\"`, keep Unicode as is, and pass the script through `osascript -` on stdin. Or write the prompt to a temporary file and run `claude "$(cat file)"`. Use plain `"` instead of curly quotes.

### B5. A `<synthetic>` zero-usage record resets the meter (medium)
- **What happened:** Claude Code writes `model: "<synthetic>"` assistant records with all-zero usage (API errors, "No response requested"). With 950k followed by one of those records: `got (0, '<synthetic>')`. Through the real hook: `Context 0k / 200k (0%).`
- **Why it matters:** After an API error near the end of a long session (when errors are most likely), the 90 % handoff silently does not fire, and the meter reports 0 %.
- **How a user recovers today:** Type `++ <request>` to force the handoff.
- **Suggested fix:** Skip records whose model is `<synthetic>` or whose usage total is 0.

### B6. The meter is stale right after /compact (medium)
- **What happened:** The transcript held 950k usage, then a `compact_boundary` record, then the summary. `context_usage` gives `(950000, …)`, and the next prompt "now continue with the next step of the eval please" wrote an early handoff (`Context 950k / 1000k (95%)`).
- **Why it matters:** A user who compacts on purpose to keep going gets moved to a new session anyway. If no window opens, they get a spurious handoff.
- **How a user recovers today:** Set `UMEM_EARLY_HANDOFF=0` for one prompt, or send a short (≤ 20 characters) first prompt after `/compact`.
- **Suggested fix:** While scanning backwards, stop at a `compact_boundary` system record and return 0 (or the summary size) when no assistant usage comes after it.

### B7. A null usage field kills the prompt hook (medium)
- **What happened:** With `"cache_read_input_tokens": null`, `harness.py hook B prompt` printed nothing (exit 0), and hook.log shows `prompt error: TypeError("unsupported operand type(s) for +: 'int' and 'NoneType'")`.
- **Why it matters:** The meter, the grounding note and the other-sessions warning all disappear for every prompt of that session, with no visible sign.
- **How a user recovers today:** Check `~/.claude/unified_memory/hook.log`. Nothing else can be done until the next assistant record.
- **Suggested fix:** Use `(u.get(k) or 0)` and wrap the meter in try/except so the note is still printed.

### B8. Provider model ids fall back to the 200k window (medium)
- **What happened:** `us.anthropic.claude-opus-5-5-v1:0`, the Bedrock ARN, `anthropic/claude-opus-5-5` and `Claude-Opus-5-5` all map to 200000. For 190k tokens: `Context 190k / 200k (95%)`, and a handoff was written. The opposite case also exists: every `claude-sonnet-5*` and `claude-opus-5*` id (including the made-up `claude-opus-50-preview`) is treated as 1M, even when the session runs without the 1M beta.
- **Why it matters:** On Bedrock or Vertex, users would be handed off at about 18 % of the real window, possibly on every prompt (B2). I did not verify which id Claude Code writes into transcripts on Bedrock; the fixture only has `claude-opus-5-5`.
- **How a user recovers today:** Set `UMEM_WINDOW=1000000`, or add the provider id as a key in `context_windows`.
- **Suggested fix:** Match with `k in model.lower()` (substring, case-insensitive), not `startswith`. Consider deriving the window from the largest usage seen so far.

### B9. A bad window value crashes the hook (low)
- **What happened:** `UMEM_WINDOW='1M' -> EXCEPTION ValueError`, and the same for `1e6`. Through `prompt()` the result is `<<EXCEPTION ValueError…>>`, so the hook prints nothing. `"claude-opus-5": "1M"` in projects.json does the same. `0` and `-5` are accepted silently, and the handoff can then never trigger.
- **How a user recovers today:** Use plain integers.
- **Suggested fix:** Parse with a fallback (accept `k` / `M` suffixes), ignore values ≤ 0, and log a warning.

### B10. The usage record falls outside the 3 MB tail (low)
- **What happened:** A 950k record followed by one 3.2 MB tool_result line gives `got (0, '')`. The real fixture's longest line is 1.17 MB, so this is plausible after a large file read or a large paste.
- **How a user recovers today:** Use `++`.
- **Suggested fix:** If the tail has no usage record, read backwards in more blocks, or cache the last-known usage per session in the `live` table.

### B11. Sidechain records are counted (low)
- **What happened:** A main record at 900k followed by an `isSidechain: true` record at 12k gives `got (12000, …)`. In the real fixture there are no sidechain records (0), so current Claude Code probably stores subagents elsewhere. Older transcripts or other clients may still mix them in.
- **Suggested fix:** Skip `r.get("isSidechain")`.

### B12. `looks_long()` is a weak signal (medium)
- **False positives, all short and quick:**
  - "Did all the tests pass? Show me the full error for each failing one." gives `['all','full','each']`, True.
  - "Is the train loss going down? Check the full log on gpu-host quickly." gives True.
  - "ok, go ahead with all of them, each one is fine, thanks a lot for this" gives True.
  - "Print the whole WER table again, the full one from the last eval, please" gives True.
  - A repeated word counts twice: "all good, all done, …" gives True.
- **Misses, all real long tasks:**
  - "Run the LID eval on the new checkpoint and write up the results in the docs for the team" has no keywords, so False.
  - "Set up streaming inference for the cache-aware model on GPU 0 and report RTF and WER" gives False.
  - "Move the data loader to webdataset shards and re-run training from the last checkpoint" gives False ("training" is not matched by `\btrain\b`).
  - The Tamil and Hindi versions of an eval task give False, because the keywords are English only.
  - Sample rates: false positives 4/7, misses 6/7.
- **Why it matters:** In the 75–90 % band, the decision is close to random relative to the real task size.
- **Suggested fix:** Match word stems (`train\w*`, `eval\w*`, `run`, `set up`, `launch`), count distinct words, add the user's common Tamil and Hindi verbs, or simply ask the user (the note could say "75 %: type ++ to move to a new session").

### B13. At 90 % almost any prompt triggers (low/medium)
- **What happened:** The boundaries behave as written (exactly 0.90 with 21 characters triggers, 20 characters does not; 0.75 with a long prompt triggers, 0.7499 does not; 400 versus 401 characters). But "yes go ahead and do that now" (28 characters) triggers, and so do "/compact keep the WER numbers and job ids" and "/model claude-sonnet-5-5[1m]". Plain "/compact" does not.
- **Why it matters:** If Claude Code passes slash commands to UserPromptSubmit (not verified here), `/compact <instructions>` at 90 % starts a handoff instead of compacting, and with B1 it may time out.
- **Suggested fix:** Skip prompts starting with `/`. Optionally require a few words, not 21 characters.

### B14. Edge cases of the `++` prefix (low)
- `++` alone (or `++   `) at 1 % writes a handoff with no request line. With no window, the empty `++` still goes to Claude.
- `++c++ is the language I want` is treated as forced, and the request becomes `c++ is the language…`.
- With `UMEM_EARLY_HANDOFF=0`, `++ go` reaches Claude with `++` still attached.
- `++` in the middle of a prompt does nothing, which is correct. Leading spaces before `++` work, also correct.
- **Suggested fix:** Require `++` followed by a space or the end of the prompt. Strip `++` only when the handoff actually runs.

### B15. Two handoffs in the same second overwrite each other (low)
- **What happened:** Two `++` prompts within one second: `1 new file(s)`, and only "second request: evaluate checkpoint B" survives. hook.log logs two handoffs to the same path, and the raw .xz is overwritten too.
- **Suggested fix:** Add milliseconds or a counter to the stamp, or open the file with `"x"` mode and retry.

### B16. With `UMEM_PROMPT_GUARD=0`, the handoff happens silently (low)
- **What happened:** `1 handoff written, hook stdout=''`. The "handoff written … no new terminal" note is dropped together with the guard.
- **Suggested fix:** Print the note even when the guard is off.

### B17. Small points (low)
- At 899999 / 1000000 the note says `(90%)` without triggering, which is confusing next to a "≥ 90 %" rule. Use `{frac:.1%}`.
- For `++` handoffs, the summary prompt starts with "whose context window just filled".
- A 120 kB pasted prompt at 80 % produces a handoff of 123,238 bytes and a 122,455-character single shell argument. Beyond about 1 MB (ARG_MAX), `claude` would fail to start in the new window, yet osascript still returns 0, so the old session is killed anyway.

## What worked
- Shell injection is not possible through the new-session command: `shlex.quote` holds for quotes, `;`, `$()`, backticks, newlines and a root path containing `'` (t07, 12/12 `shell-safe=True`).
- The monkeypatched new-terminal branch behaves as designed. Output was `{"decision": "block", "reason": "Moved to a new session (context 930k / 1000k (93%)). Handoff: …AUTO_HANDOFF_…_blockbra.md. The new window has your request; this session is ending."}`; the new window text carries the request; exactly one `sleep 6; kill -TERM 999999` was scheduled for the fake pid; the `live` row was marked ended.
- Threshold arithmetic is exact at 0.75 and 0.90, and the 20/21 and 400/401 character limits hold (t03, 13/13 PASS).
- A truncated final JSON line is skipped and the previous record is used: `(500000, …)`. Missing cache fields count as 0. A missing file or empty path gives `(0, '')` without crashing. The real 7 MB fixture parses in 0.004 s as `(599540, 'claude-opus-5-5')`.
- The stub modes behave correctly. `fail` (rc=1) and `empty` (rc=0, no output) fall back to the "mechanical fallback" handoff, which still contains the request; `ok` uses `claude -p (sonnet)`. Each case took about 0.2 s with the stub and was logged in hook.log.
- `UMEM_EARLY_HANDOFF=0` stops the handoff and keeps the meter.
- The per-prompt cost without a trigger is small: 0.17 s on the 7 MB transcript, including `archive()`. The raw .xz per handoff is about 30 kB for this transcript.
- No stray processes are left (the test killed only the process group it had started), and `harness.py check B` is OK.

## Guard
```
$ python3 $S/harness.py guard verify
guard OK: real files unchanged
```
