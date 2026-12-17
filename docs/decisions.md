# Memory Atoms — decision log

Decisions for the memory hooks (`~/.claude/hooks/umem/`, source `~/Documents/memory-atoms`). Kept apart from the LID code-switch ASR log. Format per entry: what, why, who, numbers, files, how to revert.

### M1. Shared memory for all sessions + automatic hooks (user, 2026-10-29)
- User: unified memory for every Claude session in `~/LID` (handoffs, decisions, memory, problem understanding, failure cases, strengths), and a hook so
  sessions don't hallucinate and, when the context window fills, write a handoff, open a new session and terminate — fully automated.
- **Shared memory:** `~/LID/CLAUDE.md` (entry point, loaded by every session in `~/LID` and subfolders; rules + pointers); `docs/HANDOFF_2026-10-29.md`;
  D55–D72 back-filled from sessions 0d15cd41 / 6bce258a (agent draft, checked; Saaras timeline corrected); new memory files `shared-knowledge-map`,
  `v4-performance-profile`, `next-run-plan`, `scratchpad-is-ephemeral`, `job-stop-scope`; MUCS sub-task 2 conflict added to `english-data-conversational-only`.
- **Hooks** (user settings `~/.claude/settings.json`, backup `settings.json.bak_2026-10-29`; scripts `~/LID/.claude/hooks/`; each exits silently unless the
  session is under `~/LID`, and in headless children `LID_HOOK_CHILD=1`):
  - SessionStart `lid_session_start.py`: latest manual handoff (+ newer auto handoff), newest 12 decision headings, memory index, grounding rules (~10.7k chars).
  - UserPromptSubmit `lid_prompt_guard.py`: ~60-token reminder to cite handoff / decisions / files / fresh checks, or say "not measured".
  - PreCompact matcher `auto` `lid_precompact_handoff.py` (timeout 600 s): conversation text → `codemix/docs/handoffs_auto/raw/`; headless
    `claude -p --model sonnet` (tools disallowed) writes `AUTO_HANDOFF_<time>_<session>.md` (mechanical fallback on failure; log `hook.log`, list
    `INDEX.md`); opens a new Terminal window with `claude` in `~/LID` told to continue from it; returns `continue: false`; SIGTERM to the session's
    `claude` process after 6 s. Manual `/compact` untouched. Switches: `LID_AUTOHANDOFF_DRYRUN=1`, `_MANUAL=1`, `_NEW_SESSION=0`, `_KILL=0`.
- Tests: pipe tests pass (silent outside `~/LID` / in children); dry run on the 6bce258a transcript wrote a correct handoff in 12 s via `claude -p`
  (test files removed); ancestor detection found this session's `claude -r` (pid 1831, not killed); Terminal automation works (test window).
  Not tested end to end: a real auto-compaction (fires only when a context fills).
- Revert: remove the three entries under `hooks` in `~/.claude/settings.json` (or restore the backup); delete `~/LID/.claude/hooks/`.

- Moved from `~/LID/codemix/docs/decisions.md` D80 on 2026-10-29.

### M2. Unified memory made global for all Claude sessions + compressed searchable conversation archive (user, 2026-10-29)
- User: pass the memory setup to every session in the terminal (all directories), automated; a unified directory memory; store conversations and
  context compactly so they can be retrieved without filling the Mac's disk.
- **One global script** `~/.claude/hooks/umem/umem.py` replaces the LID-only hooks of D80 (`~/LID/.claude/hooks/` deleted). User settings
  (backup `~/.claude/settings.json.bak_2026-10-29_umem`): SessionStart → `session-start`; UserPromptSubmit → `prompt`; PreCompact `auto` →
  `precompact`; SessionEnd → `session-end`. Headless children (`CLAUDE_UMEM_CHILD=1`, `--no-session-persistence`) are ignored.
- **Project resolution:** longest registered root in `~/.claude/unified_memory/projects.json` (LID registered with its own handoffs /
  decisions / `handoffs_auto`), else git root, else cwd. Store `~/.claude/unified_memory/projects/<slug>/` (handoffs/, raw/*.txt.xz,
  sessions.log, notes.md); global index `PROJECTS.md`. Global instructions + learned user preferences: `~/.claude/CLAUDE.md`.
- **Context full:** handoff via headless Sonnet (mechanical fallback); new window only in Terminal.app / iTerm (`TERM_PROGRAM`); the old
  session is ended only if the new window opened (IDE / desktop sessions keep running after writing the handoff).
- **Archive** `~/.claude/unified_memory/conversations.db`: user + assistant text only (no tool output, no harness notifications), one LZMA
  blob per session + a contentless FTS5 index (unicode61; Hindi / Odia / Tamil / Latin tokens checked). Backfill of 27 transcripts (202 MB on
  disk) in ~2 s: 24 sessions, 2,908 messages, text 2.16 MB → 0.69 MB compressed, db 2.02 MB after optimise + VACUUM. CLI: `search`, `show`,
  `sessions`, `stats`, `ingest-all`. Example: "AudioSim" found the 2026-10-20 RIR-project session where the same repo was first asked about.
- Tests: session-start in ~/LID, ~/LID/codemix (both → LID), ~/Documents/RIR, /private/tmp; prompt; session-end; precompact dry run on a
  synthetic transcript (9 s); test output removed. Two stray transcripts from headless test calls deleted. Not yet seen end to end: a real
  auto-compaction.
- Revert: remove the four `umem.py` entries from `hooks` in `~/.claude/settings.json` (or restore the backup); delete `~/.claude/hooks/umem`,
  `~/.claude/unified_memory`, `~/.claude/CLAUDE.md`.

- Moved from `~/LID/codemix/docs/decisions.md` D81 on 2026-10-29.

### M3. Early handoff carrying the request, live-session awareness, memory web view, caveman plugin (user, 2026-10-29)
- User: when the context is nearly full (they said 97 %) and they give a long task, hand everything to a new session instantly and run the
  request there (no auto-compact); use the caveman plugin by default; a localhost web view of the unified memory as atoms (sessions) with the
  shared context; conversations stored compactly; concurrent sessions aware of each other's tasks so they don't mix up responses.
- **Context meter + early handoff** (`umem.py prompt`): tokens of the last request from the transcript's usage record / window from
  `projects.json` (`context_windows`: claude-opus-5 / sonnet-5 / fable-5 = 1M, default 200k; this session measured 534k-573k without compaction on
  claude-opus-5-5, so 1M is verified only for Opus 5.5). Trigger: >= `handoff_at` 0.90 (prompt > 20 chars), >= `long_task_at` 0.75 with a
  long-looking prompt (> 400 chars or >= 2 task words), or a `++` prefix. Writes the handoff (caveman-terse, request first, `handoff_model`
  sonnet), opens a new Terminal / iTerm session with the handoff + the request, blocks the prompt (`decision: block`) and ends the old session.
  97 % was not used: auto-compact may fire before it; the thresholds are editable. Dry run on this session (80k chars): 71 s, 23 kB handoff
  with the request first (a drafted entry was misnumbered "D89" → next sessions must check drafts). Not instant: ~1 min is the summary call.
- **Live-session registry** (tables `live`, `touches`, `handoffs` in `conversations.db`): register at start / every prompt (task = prompt),
  PID liveness check; each prompt lists other live sessions with task + edited files and a rule not to take their work as its own;
  PreToolUse / PostToolUse (Edit | Write | NotebookEdit) record edits and warn before editing a file another live session edited in the last 3 h.
  Tested with a fake second session bound to a `sleep` process: listed, edit warning shown, gone once the process ended; fake rows removed.
- **Web view** `umem_web.py` + `umem_web.html` (stdlib server, 127.0.0.1:8791; d3 7.9.0): atoms = sessions (colour = project, orbits by message
  count, electrons = live), arcs = handoff / same files / shared topics (TF-IDF cosine >= 0.18) / sequence; search; full conversation per atom.
  First render: 24 sessions, 18 topic + 12 sequence arcs. Running as a plain background process; installing it as a login item (launchd) was
  blocked by the permission classifier as persistence → left to the user (command in the reply).
- **Caveman** `caveman@caveman` 4.0.1 installed at user scope (`claude plugin marketplace add JuliusBrussee/caveman`, `claude plugin install
  caveman@caveman --scope user`); only the Claude Code plugin (4 local Node hooks reviewed: no network), not the `npx @caveman-ai/cli` installer
  (which also changes other agents and enables Auto model routing / proxy / browse). Apache 2.0.
- Revert: `claude plugin uninstall caveman@caveman`; remove the PreToolUse / PostToolUse `umem.py` entries (backup
  `~/.claude/settings.json.bak_2026-10-29_umem2`); `UMEM_EARLY_HANDOFF=0` to keep the meter without handoffs; kill the web server.

- Moved from `~/LID/codemix/docs/decisions.md` D82 on 2026-10-29.

### M4. Memory Atoms tested by 7 agents, fixed, documented, published as private REDFLAG-bugs/memory-atoms (user, 2026-10-29)
- User: simple-English documentation, a private GitHub repo in their personal account, check every feature with 7 agents for edge cases and
  recovery. Answers: account REDFLAG-bugs, repo `memory-atoms`, code + docs + tests only (no conversations), sandbox-only tests.
- Harness `tests/harness.py`: per-agent sandbox HOME, stub `claude` / `osascript`, forced `UMEM_NEW_SESSION=0` / `UMEM_KILL=0`, settings check,
  real-file guard (fingerprints). 7 agents (A project/session start, B meter/early handoff, C handoff/precompact, D archive/search, E live sessions,
  F web view, G settings/integration): 111 findings, 14 high. Guard OK for all; the one real change (projects.json) was the author's own edit
  that disabled early handoff while B1–B3 were open. Own finding: `uninstall.sh` in a temporary HOME killed the real web server (unscoped pkill).
- Fixes (umem.py rewritten): background handoff worker (hook returns in 0.14 s), no auto handoff where no window can open, agent messages never
  trigger, guarded hook commands (`exit 0` if the script is missing), tolerant reads / config validation / silent logging, one-transaction
  archive + WAL + 3 s lock wait + throttled archiving (every 2 min / on change), Indic-safe FTS tokenizer (`categories 'L* N* Co M*'`; index
  rebuilt from stored blobs), safe search fallback, PID + start-time session identity, flattened other-session prompts, osascript argv,
  raw text moved out of project folders (removed empty `codemix/docs/handoffs_auto/raw`), unique handoff names, locked PROJECTS.md, web view
  timeouts / Host check / bundled d3 / escaping / version-based redraw, scoped pkill. `tests/regression.py`: 29 / 29 pass (sandbox and repo).
- Deployed to `~/.claude/hooks/umem` (backup `umem.bak_<ts>`), settings hooks replaced with guarded commands (backup), DB migrated + chmod 600,
  early handoff re-enabled (0.90 / 0.75), web server restarted. Global `~/.claude/CLAUDE.md`: handoffs terse by design, repo pointer.
- Repo: `~/Documents/memory-atoms` → private GitHub REDFLAG-bugs/memory-atoms (README, docs/GUIDE, RECOVERY, TESTING, 7 reports, src, config, scripts,
  tests incl. agents' scripts without saved outputs; synthetic fixtures via `tests/make_fixture.py`; screenshot from synthetic data).
- Known limits kept open: two terminals on one session id; PreToolUse additionalContext unverified; compaction-marker name unverified; old
  session not closed when its PID cannot be found; archive holds pasted secrets (mode 600, local only).

- Moved from `~/LID/codemix/docs/decisions.md` D83 on 2026-10-29.

### M5. Per-folder memory + on-demand recall of other projects, quick cited answers (`ask`), one handoff per session (user, 2026-10-29)
- User: data unified and shared, but `claude` in a folder loads that folder's handoffs / decisions / memory; other context fetched only when
  needed; a "search all conversations" quick-answer with a small model (Haiku) that shows the answer and highlights the responsible text.
- Incident: session 00000001's request was sent twice (02:17:37, 02:18:21) while its first handoff was being written → two workers, two new
  sessions (8dce5af2, 1bc7d385) with the same task. User chose 1bc7d385 to build and asked to stop the other; 8dce5af2 (PID 16028, no edits)
  stopped with SIGTERM. Fix: a second early handoff for a session is refused while its job file exists (`prompt()` in umem.py).
- `umem.py ask "question" [-p project] [-m model] [--no-model] [--json]`: FTS (any non-stop word, OR) over the archive → 10 messages
  (1,200-char windows around the hits) + 3 matching sections of registered decisions / notes / latest handoff → secrets redacted
  (hf_, ghp_, github_pat_, sk-, AKIA, xox, private keys, token= / password: …) → one `claude -p --model haiku --tools "" --no-session-persistence`
  call (user's own login) → JSON answer + cites; each quote is located in its source (exact, case/space-insensitive, ≥ 60 % longest run) and
  kept only if found; spans highlighted (ANSI in a terminal, `<mark>` on the web). Config key `ask_model` (default haiku).
  Measured "why WAL mode" on the Mac: CLI 7.18 s / $0.00227, web 8.82 s / $0.00085 (claude-haiku-5-5), 13 sources, 4 verified cites
  (00000001 #0/#69, 00000002 #13, D78). Test call: 3.0 s / $0.00044.
- `umem.py recall [name|path] [words]`: another project's latest handoff, decisions, memory index, sessions, live sessions (ask them via
  ListAgents + SendMessage) and matching archived messages; no argument lists projects; a registered root wins over an equal-name one.
- Prompt hook: one-line pointer to `recall` when a prompt names another project (name ≥ 3 chars, not a sub-folder of this project, or a path
  inside it; home folder excluded) and to `ask` when it refers to past work ("last time", "we decided", "previous session" …). No model call.
  SessionStart now names `ask` / `recall`.
- Web view: Ask button / Enter → `/api/ask` (needs header `X-Umem-Ask: 1`, so other pages cannot spend calls; one call at a time; answers
  cached 1 h); answer card flashes, cited passages marked, click opens the message with the passage marked.
- Tests: `tests/regression.py` 43 / 43 pass in a fresh sandbox (14 new: cites verified / invented quotes dropped, bad / failed model output,
  --no-model, not found, redaction, locate, recall, hints, one-handoff guard, web header + answer). Stub modes `ask`, `askbad` in harness.
- Installed to `~/.claude/hooks/umem/` (backup `~/.claude/hooks/umem_bak_2026-10-29_ask/`), web server restarted; docs: memory-atoms README,
  GUIDE §3/§4/§6, TESTING; `~/.claude/CLAUDE.md`. Repo changes not committed / pushed (waiting for the user).
- Limits: answers only from archived text (prompts + replies, no tool output); the secret filter is pattern-based; quotes that the model
  paraphrases too much are dropped (answer still shown).
- Revert: copy the backup folder back over `~/.claude/hooks/umem/`, restart the web view (`sh ~/Documents/memory-atoms/scripts/start-web.sh`),
  `git -C ~/Documents/memory-atoms checkout .`.
- **Change (user, same day):** "by haiku model i mean, getting the task to be done like a /btw side-bar using the haiku 5.5 -- no api
  calling and costing". Now: `/ask <question>` skill (`~/.claude/skills/ask/SKILL.md`, `context: fork`, `agent: archive-answerer`) runs the
  Haiku subagent `~/.claude/agents/archive-answerer.md` (`model: haiku`, tools: Bash) inside the session: `umem.py ask --sources` →
  answer → `umem.py cite "q" S<n> "quote" …` (verified quotes in **bold**, NOT FOUND ones dropped). No `claude -p` process; plan usage only.
  Equivalent test (general-purpose agent, model haiku, same instructions; new agent types load only in new sessions): 12.9 s, 3 tool
  calls, 42k subagent tokens, 3 / 3 quotes verified. CLI / web `ask` now default to no model (`ask_model` default `none`); `-m haiku`
  keeps the optional `claude -p` path. Tests 46 / 46. Files also in `~/Documents/memory-atoms/config/claude/`; `install.sh` copies them.
- Moved from `~/LID/codemix/docs/decisions.md` D84 on 2026-10-29.

### M6. Memory Atoms became its own project in ~/Documents; decision log split from LID (user, 2026-10-29)
- User: "the decisions collected for this memory-atoms should be different compared to the codeswitch … remove the entire project from
  LID - to Documents - as a more sophisticated hook source. for now, push this much".
- `~/memory-atoms` → `~/Documents/memory-atoms`; registered in `~/.claude/unified_memory/projects.json` ("Memory Atoms (memory hooks)",
  decisions `docs/decisions.md`, handoffs `docs/HANDOFF_20*.md`). LID D80–D84 → M1–M5 here; LID keeps one-line pointers so its numbers stay.
  `~/LID/CLAUDE.md` hooks section now points here; path references updated in README, GUIDE, config example, `~/.claude/CLAUDE.md`.
- Pushed commit `bbdd97b` to private REDFLAG-bugs/memory-atoms (anonymous access 404). Tests 46 / 46 before the push.
- Installed hooks stay at `~/.claude/hooks/umem/` (settings unchanged). Revert: `mv ~/Documents/memory-atoms ~/memory-atoms`, remove the
  projects.json entry, restore the LID entries from this file.

### M7. No new session without the user's OK; the meter shows model and window source (user, 2026-10-29)
- User: "before starting any session i need to see the context window - and I should verify before you start another session."
- Cause found: LID session 1bc7d385 (claude-opus-5-5) was auto-compacted by Claude Code at 14:04 with 206,417 tokens in its last request
  (13:10, which succeeded, so the window was larger than 200k then); the PreCompact hook opened a new window and ended the session. The
  meter (206k / 1000k ≈ 21 %) matched the configured 1M. Session 00000001 (same model) reached 766,557 tokens without compaction. Why the
  14:04 compaction happened is not recorded. A first proposal (200k unless `[1m]`) was dropped: it contradicts the 766k session.
- Change (`src/umem.py`): `window_info()` returns the size and its source; `meter_text()` shows used / window / % / model / source.
  `confirm_new_session` (default true): threshold → numbers shown once as a systemMessage, prompt not blocked, nothing moves;
  `++ <request>` → numbers shown, request kept in `store/pending/<sid>.json`, waits; `++ok` → handoff + new window (old flow);
  `++no` → cancel. PreCompact → handoff written, numbers shown, no window, session not ended. Each auto-compact logs the meter to `hook.log`.
- Tests 50 / 50 (4 new M7 checks; test session ids made unique per run). Docs: README, GUIDE, `projects.example.json`.
- Revert: `"confirm_new_session": false` in `~/.claude/unified_memory/projects.json` (older automatic flow), or `git revert` this commit.

### M8. Audit fixes: start text fits, meter from real compactions, secrets redacted when stored, web view up (user, 2026-11-17)
- User: "check on the memory atoms -- is it working as per my rules ... check the security, objectives" then "fix all the parts - that's
  either down or not working properly". Audit found (LID session 30896aa2):
  - SessionStart text was 16.7-28.7 KB; Claude Code saved it to a file and showed the session a 2 KB preview only.
  - The meter never warned: 10 auto-compactions in `hook.log` (29 Oct-17 Nov) at 27-96 % of the assumed 1M window (Opus 5.5: 265k-835k).
  - Web view not running; `pkill -f` in start-web.sh / uninstall.sh (user rule: kill by PID only).
  - A real-looking `ghp_` token pasted 2026-10-10 (session 90b925b6) stored in the archive; `sk-` pattern matched a URL ("task-sound...").
  - `hook.log` `error: KeyError('')` (2026-10-30): umem.py run without a command.
  - `~/.claude/CLAUDE.md` still described the pre-M7 automatic move; LID `codemix/docs/handoffs_auto/` untracked but not git-ignored.
- Fixes (`src/umem.py`): session start capped at `start_chars` 9000 (handoff excerpt + full path + "read the full handoff"; MEMORY.md only
  pointed to, Claude Code loads it); LID start text now 8,757 chars. `compactions.jsonl` (recorded at each auto PreCompact; seeded with the 10
  from hook.log, rounded to k); warning at 90 % / 75 % of the smallest one for the model family (Opus 5: 238k / 199k; Fable 5: 610k / 509k),
  optional `handoff_tokens` / `long_task_tokens`. `messages()` redacts secrets before archive / raw / handoff; `(?<![A-Za-z0-9])sk-`;
  CLI `redact-archive` (ran: 2 sessions redacted, 0 raw files; 0 ghp_ tokens left). Unknown command: usage on stderr, no log entry.
- Scripts: `stop-web.sh` (PID file `~/.claude/unified_memory/web.pid`, kills only if the command is umem_web.py); start-web / uninstall use it.
  Web view started (pid recorded, HTTP 200).
- Docs: GUIDE, RECOVERY, README, `config/CLAUDE.global.example.md`, `~/.claude/CLAUDE.md` (M7/M8 flow). LID `codemix/.gitignore` +
  `docs/handoffs_auto/`.
- Tests: `tests/regression.py` 57 / 57 (7 new M8 checks), guard OK.
- Installed to `~/.claude/hooks/umem/` (backup `~/.claude/hooks/umem_bak_<ts>_m8`); archive backup `conversations.db.bak_<ts>_m8` (mode 600;
  holds the unredacted token, like `conversations.db.bak_20261029020629`).
- Not fixed here: the token itself must be revoked on GitHub; Claude Code's own transcript of 90b925b6 still contains it. The 9,000-character
  limit assumes Claude Code's inline limit is about 10,000 (16.7 KB was already persisted); check that a new session gets no
  `hook-*SessionStart*` file in its tool-results.
- Revert: copy the backup folder over `~/.claude/hooks/umem/`; delete `compactions.jsonl`; `git revert` this commit.

### M9. Verified with measured numbers + independent review; M8 meter corrected, 11 review findings fixed (user, 2026-11-17)
- User: "check the entire script and get it verified. I need the proper numbers".
- **Compactions (source: `compactMetadata.preTokens` in the 12 compaction records of `~/.claude/projects/*/*.jsonl`):** two kinds.
  Full window: 966,975 (Fable 5.2), 967,060, 973,009 (Opus 5.5), 1.2-4.1 min after the last reply. Idle: 9 cases, 265,477-835,066 tokens,
  55.4-58.1 min after the last reply. Idle compaction is not certain: 12 idle gaps >= 55 min at 294k-830k ended without one; none below 265k.
  **M8 was wrong** to read 265k as a size limit (warning at 238k). Now: `compactions.jsonl` rows carry `idle_min` (precompact computes it);
  the warning uses full-window rows only (Opus 5 / Fable 5: 870k / 725k); idle rows add an "idle risk" note above 90 % of the smallest.
  File reseeded with the 12 exact values (old rounded file kept as `compactions.jsonl.m8_rounded`).
- **Inline limit (source: 30 SessionStart records in transcripts + their saved files):** counted in characters; 9,450 shown inline, 10,278
  saved to a file (smallest saved). Start text now LID 8,757 / memory-atoms 3,555 chars.
- **Timing on real data (Mac, median of 5):** session_start 4 ms; context_usage on the 45.4 MB transcript 13 ms; messages()+redaction on it
  310 ms; Python import 40 ms. Reviewer (synthetic 44 MB): archive() 4.78 s, session_end() 5.47 s (15 s budget).
- **Independent review (general-purpose agent, read-only + sandbox probes):** 11 findings, 0 high. Fixed: (1) prompt text skipped redaction
  (live task, pending 0644, jobs, handoff request, claude -p, osascript argv) -> prompt redacted on entry, pending 0600; (2) rebuild_fts
  not atomic (index empty after a failure) -> explicit BEGIN/COMMIT incl. DDL; (3) bare `++` did nothing -> shows the numbers and waits;
  (4) missed forms (private key body, JWT / Bearer, URL credentials) -> added; (5) broad `token|password = value` rule destroyed ordinary
  text (`blank token: <blank_id>`, `sk-learn-...`) -> stored text uses token shapes only, the broad rule only for ask/web/model output;
  (6) redact-archive now also covers handoff .md files, sessions.log, PROJECTS.md, pending, live.task, handoffs.request, per-item errors;
  (7) start_chars inf/nan/negative and cut() marker overshoot -> clamped 2,000-9,500, marker inside the limit; (8) idle compactions
  set the threshold -> see above; (9) kill without a process start time -> no kill; (10) double `++ok` / ++ok with handoffs off -> clear
  block; (11) other projects' notes in session start -> flattened and marked as data.
- **Archive redaction now:** 3 items: the `ghp_` token (90b925b6), a `https://user:...@github` clone URL (ee589c0e, new in M9), and
  the M8 false positive in 485ccb7b (a `sed 's/^hf_token=...'` command) restored from the M8 backup and re-cleaned (0 redactions left there).
- Tests: `tests/regression.py` 65 / 65 (8 new M9 checks), guard OK. Installed (backup `~/.claude/hooks/umem_bak_<ts>_m9`).
- Revert: copy the m9 backup over `~/.claude/hooks/umem/`; `mv compactions.jsonl.m8_rounded compactions.jsonl`; `git revert`.
