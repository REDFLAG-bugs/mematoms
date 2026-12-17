# Agent D: compressed archive and search

Area: `db()`, `archive()`, `load()`, the CLI commands (`search`, `show`, `sessions`, `stats`, `ingest-all`), and archiving at session end.
Code tested: `src/umem.py` as copied into sandbox D. Every run went through `harness.py` (HOME = sandbox D).
Tests: `tests/D/t01 … t14` plus `_common.py`. Re-run all of them with `sh tests/D/run_all.sh`, or one with
`python3 harness.py py D tests/D/<file>.py`. Each test prints `[PASS]` when the code did the right thing and `[BUG ]` when it did not.

## Summary

| id | finding | severity | reproduced | test file |
|----|---------|----------|------------|-----------|
| D1 | Two archives of the same session running at once leave duplicate index rows. Search then shows every hit twice, or crashes with `IndexError` | high | yes (5 of 20 real two-process rounds; also forced every time) | t02_interleave_dupes.py, t03_two_process_race.py |
| D2 | The tokenizer splits Hindi, Odia and Tamil words at vowel signs. `हिंदी` is indexed as `ह` + `द`, so searches return wrong matches and rank them first | high | yes | t05_search_results.py |
| D3 | 14 of 27 everyday queries crash the CLI with a Python traceback (`office-ல`, `don't`, `3:30`, `C++`, `NOT`, `OR`, an unclosed `"`, an empty query) | medium | yes | t04_query_syntax.py |
| D4 | `archive()` is not atomic. If the second step fails (disk full), the session is still listed but can no longer be found by search | medium | yes | t12_readonly_diskfull.py |
| D5 | Any open reader blocks the hooks. The prompt hook waits **30.5 s** and then gives up | medium | yes | t07_long_reader.py |
| D6 | One bad line (a non-UTF-8 byte, a lone surrogate, or a JSON line that is not an object) means the session is never archived. `ingest-all` stops with a traceback and skips every transcript after it | medium | yes | t09_big_and_bad_input.py, t10_ingest_all_bad_late.py |
| D7 | If `hook.log` cannot be written (read-only or full disk), every hook exits with code 1 and a traceback. SessionStart context is lost | medium | yes | t12_readonly_diskfull.py |
| D8 | A corrupt DB gives a traceback in every CLI command. One damaged blob breaks *all* searches, not only that session's | medium | yes | t11_corruption.py |
| D9 | The documented rebuild (`rm db && ingest-all`) only restores sessions whose transcript is still on disk. Sessions held only in the archive are gone | medium | yes | t11_corruption.py |
| D10 | Privacy: pasted secrets and `!` shell output are stored and can be searched. The DB file is mode 0644 | medium | yes | t13_privacy.py |
| D11 | Prompts sent with an image (list-form user content) are not archived at all | medium | yes (synthetic record) | t13_privacy.py |
| D12 | `--role` is applied after `LIMIT n*3`, so `-r user` can print "no matches" when matches exist | low | yes | t05_search_results.py |
| D13 | `show`: an unknown id prints nothing; an ambiguous prefix silently picks one session; `%` and `_` act as wildcards; a start past the end prints nothing | low | yes | t06_show_sessions_stats.py |
| D14 | `stats` on an empty archive prints `None messages` | low | yes | t06_show_sessions_stats.py |
| D15 | If the transcript becomes empty (0 bytes), the next prompt hook deletes that session's archived copy | low | yes | t01_idempotency_regrow.py, t14_misc.py |
| D16 | The first prompt of every new session writes a `FileNotFoundError` line to hook.log | low | yes | t14_misc.py |
| D17 | Small CLI rough edges: `-n 0` prints "no matches"; `-n -1` prints 1 hit; a query starting with `-` needs `--` | low | yes | t05, t14 |
| D18 | Every prompt recompresses the whole session (LZMA preset 9 EXTREME). A session with 10 MB of text costs 4.4 s per prompt | low | yes | t09_big_and_bad_input.py |

## Findings

### D1. Overlapping archives duplicate the index, and search crashes (high)

**What I did.** `archive()` commits in two steps:
1. delete the old `idx` and `fts` rows;
2. compress, then insert the new rows.

Between those steps nothing stops a second `archive()` of the same session from running. t02 runs archive B inside archive A's `lzma.compress` call, which is the gap between the two steps. A read the transcript slightly earlier (103 messages); B read it later (108). t03 needs no tricks: it starts the `prompt` and `session-end` hooks (plus a second `prompt`) for the same session at the same moment, 20 times.

**What happened.**
```
  sessions.n_msgs=103  idx rows=211  max seq=107  duplicated seqs=103  fts docs=211
  search 'Odia': rc=0, 14 hit lines, 7 distinct
  word only in the newer tail: exception
  rc 1 ... stderr tail: ['IndexError: list index out of range']
```
The real two-process run:
```
  round 5: idx rows 216 for 108 messages
  round 12: idx rows 324 for 108 messages
rounds with duplicated index rows: 5/20; 'database is locked' lines in hook.log: 0
```

**Why it matters.** Search shows duplicate hits. If the run that finished last read fewer messages, the index points past the end of the stored message list, and `search` crashes for any word in those messages. When the last archive was session-end's, the damage stays: nothing re-archives that session again.

**How a user recovers today.** Run any later archive of that session (the next prompt does it, because it deletes all index rows for the session first), or run `umem.py ingest-all`, as long as the transcript still exists.

**Suggested fix.** Do the delete and the insert in one transaction, opened with `BEGIN IMMEDIATE` *after* compressing. In `search`, skip a row when `seq >= len(msgs)`. Dedupe hits by `(sid, seq)`.

### D2. Indic words are cut at vowel signs, giving wrong matches (high)

**What I did.** I archived `தமிழ் பேசு. हिंदी में. ମୁଁ ଭଲ` and one unrelated sentence, `हाँ दो बजे मिलते हैं`, then listed the index terms with `fts5vocab`.

**What happened.**
```
Indic index terms: ['द', 'म', 'ह', 'ଭଲ', 'ମ', 'ச', 'தம', 'ப', 'ழ']
search 'हिंदी' -> ['[falsepos #0] ... …हा', '[ranksess #0] ... …தம']
search 'தமி' -> matches தமிழ்
```
`unicode61` counts combining marks (matras, virama, anusvara) as separators. `हिंदी` becomes the phrase `ह द`, which also matches `हाँ दो`. That false match ranked **first**. With `categories 'L* N* Co M*'` the same data gives the right answers:
```
with categories 'L* N* Co M*': हिंदी -> [2]  தமி -> []  தமி* -> [3]
```

**Why it matters.** This user's conversations are full of Hindi, Odia and Tamil (code-switch ASR work). Short Indic queries return noise, and the noise outranks the real hits.

**How a user recovers today.** Put the Indic query in quotes and check the snippets by eye. There is no clean workaround.

**Suggested fix.** Use `tokenize="unicode61 remove_diacritics 0 categories 'L* N* Co M*'"`. Existing databases have to be rebuilt: drop the `fts` table, then run `ingest-all`. Archived sessions that no longer have a transcript can be re-indexed from the `convo` blobs.

### D3. FTS query syntax errors crash the CLI (medium)

**What happened** (t04, 27 queries):
```
'office-ல'       rc=1 TRACEBACK sqlite3.OperationalError: no such column: ல
"don't"          rc=1 TRACEBACK sqlite3.OperationalError: fts5: syntax error near "'"
'NOT'            rc=1 TRACEBACK sqlite3.OperationalError: fts5: syntax error near "NOT"
'"unbalanced'    rc=1 TRACEBACK sqlite3.OperationalError: unterminated string
'C++'            rc=1 TRACEBACK sqlite3.OperationalError: fts5: syntax error near "+"
'3:30'           rc=1 TRACEBACK sqlite3.OperationalError: no such column: 3
'*'              rc=1 TRACEBACK sqlite3.OperationalError: unknown special query:
''               rc=1 TRACEBACK ...
'"office-ல"'     rc=0 [indicses #0] … office-ல meeting …        (quoted: works)
'office ல'       rc=0 works
```

**What worked.** Plain words, `"phrases"`, `Odia*`, `text:Odia`, and Hindi, Tamil and Odia words.

**Why it matters.** `office-ல` is exactly the target format this project uses, and `3:30` and `don't` are ordinary things to type. The user gets a 10-line traceback instead of a hint.

**How a user recovers today.** Wrap the query in double quotes: `search '"office-ல"'`.

**Suggested fix.** Catch `sqlite3.OperationalError` around the MATCH. Retry once with every token quoted (`'"' + t.replace('"', '""') + '"'`). If that also fails, print one line explaining the syntax.

### D4. `archive()` is not atomic (medium)

**What I did.** I simulated a full disk (SQLITE_FULL, via `max_page_count`) while a grown transcript was being re-archived.

**What happened.**
```
== simulated disk full during archive: OperationalError('database or disk is full')
  before {'sessions': 1, 'convo': 1, 'idx': 108, 'fts_docs': 108}
  after  {'sessions': 1, 'convo': 1, 'idx': 0, 'fts_docs': 0}
  sessions lists it: True | search 'Odia' finds it: False
```
The first step (deleting the old index) had already committed.

**Why it matters.** The session looks archived (`sessions` and `show` work) but cannot be found by search, and nothing reports it. The same state appears if the hook process is killed during compression.

**How a user recovers today.** Free disk space, then `ingest-all`, or wait for that session's next prompt.

**Suggested fix.** Same as D1: one transaction for the delete and the insert.

### D5. A long reader stalls the hooks for 30 s (medium)

**What I did.** One process held a read transaction for 75 s while the prompt hook ran. Real holders would be a paused `umem.py sessions | less`, a web UI query, or a backup.

**What happened.**
```
journal_mode: delete
prompt hook: rc=0 took 30.9s, stdout 315 chars      (second run: 30.5 s)
hook.log: ["... register/archive failed: OperationalError('database is locked')"]
```
Session-end has two separate writes (`register`, then `archive`), so it would wait up to about 60 s. I did not measure that.

**Why it matters.** The user's prompt is held for 30 s, and that turn is not archived.

**How a user recovers today.** Close the reader. The next prompt archives normally.

**Suggested fix.** Turn on `PRAGMA journal_mode=WAL` (readers stop blocking writers). Give the hooks a short busy timeout (about 2 s) and keep 30 s only for the CLI. Have `sessions` call `fetchall()` before printing.

### D6. One bad line means a session is never archived, and ingest-all stops (medium)

**What happened** (t09, archive of a valid prompt followed by one bad line):
```
  archive(latin1   ) -> RAISES UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe9 ...
  archive(surrogate) -> RAISES UnicodeEncodeError: 'utf-8' codec can't encode character '\ud83d' ...
  archive(nonobject) -> RAISES AttributeError: 'list' object has no attribute 'get'
  archive(truncated) -> ok (1, 69, 128)
```

t10 puts the bad byte after about 100 kB of good lines:
```
ingest-all rc 1
  stdout: aaaa-goo     1 msgs ...
  stderr last: ["UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe9 in position 5316 ..."]
ingest-all does not abort on one bad transcript -- rc=1; zzzz archived: False
```

When the bad byte is inside the first read chunk, `ingest-all` instead skips that file **silently**, because the cwd probe hits the error and sees no cwd (t09). Either way, no line is printed for the skipped file.

In the hooks the error is caught and logged (rc 0), so it never breaks the session. But every later prompt fails the same way, so that session never reaches the archive.

The surrogate case is realistic: JavaScript string slicing can cut an emoji in half, and the result is written as `\ud83d`.

**How a user recovers today.** Find the bad line (`python3 -c "open(p, encoding='utf-8').read()"` shows the position), remove or fix it, then `ingest-all`.

**Suggested fix.**
- Open transcripts with `errors="replace"`.
- Skip records that are not dicts.
- Encode the payload with `errors="surrogatepass"`, or clean the text first.
- In `ingest-all`, wrap each file in `try`, print `skip <id>: <error>`, and carry on.

### D7. Hooks raise when hook.log cannot be written (medium)

**What I did.** I made the store directory read-only (`chmod 555`) and `hook.log` read-only (`chmod 444`). This is what a read-only or full disk looks like.

**What happened.**
```
  session-start rc=1 stdout=    0 TRACEBACK: PermissionError: [Errno 13] Permission denied: '.../unified_memory/hook.log'
  prompt        rc=1 stdout=    0 TRACEBACK: PermissionError ...
  session-end   rc=1 ...   post-tool rc=1 ...
```
The catch-all in `main()` calls `log()`, and that call raises again. Session-start's `register` error goes through `log()` as well, so the SessionStart context is never printed.

By contrast, with only the DB file read-only (`chmod 444`) every hook was clean: rc=0, errors logged, session-start still printed 4024 chars of context.

**Why it matters.** The user sees hook errors on every prompt and tool call, and gets no project context at session start.

**How a user recovers today.** Free disk space or fix permissions on `~/.claude/unified_memory`.

**Suggested fix.** Make `log()` itself swallow `OSError`.

### D8. A corrupt DB gives tracebacks, and one bad blob breaks all searches (medium)

**What happened** (t11):
```
== first 512 bytes overwritten
  stats   rc=1 TRACEBACK sqlite3.DatabaseError: file is not a database   (same for sessions, search, show)
  hook prompt  rc=0 stdout=0 chars  log=["register/archive failed: DatabaseError(...)", "prompt error: DatabaseError(...)"]
== truncated 155648 -> 77824 bytes
  stats   rc=1 TRACEBACK sqlite3.DatabaseError: database disk image is malformed
== one compressed blob cut in half (session 'fixture'); 'second' is intact
  search Odia rc 1 ['_lzma.LZMAError: Compressed data ended before the end-of-stream marker was reached']
```
The hooks stay quiet (rc 0), but the prompt hook's grounding note disappears and archiving stops for good. The only trace is in hook.log, so the user does not notice.

**How a user recovers today.** `rm ~/.claude/unified_memory/conversations.db && umem.py ingest-all`. This also wipes the `live`, `touches` and `handoffs` tables. For a single bad blob, re-archive that session if its transcript exists.

**Suggested fix.**
- Catch `DatabaseError` in the CLI and print the recovery command.
- In `search`, wrap `load()` in `try` and skip that session with a warning.
- Optionally run `PRAGMA quick_check` in `stats`.

### D9. The rebuild loses sessions that only the archive held (medium)

**What I did.** Session `second` was archived from a transcript outside `~/.claude/projects`. Then I deleted the DB and ran `ingest-all`.

**What happened.**
```
   archived 1 sessions: text 0.09 MB -> compressed 0.03 MB; db 0.15 MB
rebuild restores sessions whose transcript is gone ... -- 'second' had no transcript under ~/.claude/projects, so it is lost
```

**Why it matters.** Claude Code deletes old transcripts (its cleanup period setting; I did not check the value on this machine). After that, the archive is the only copy. Deleting the DB to fix D2 or D8 then loses history for good.

**How a user recovers today.** Back up `conversations.db` before deleting it. Old sessions can be pulled out of the old file with `sqlite3` and `lzma` if it still opens.

**Suggested fix.** Rebuild the FTS index from the `convo` blobs (a `reindex` command) instead of from transcripts. Back up the DB file before any destructive step.

### D10. Privacy: secrets stay readable, and the file is world-readable (medium)

What is stored, and whether it can be found through the index (t13):
```
record shape                           stored in blob  in FTS vocabulary
user prompt with pasted secret         True            True
system-reminder inside prompt          False           False
task-notification                      False           False
slash command                          False           False
! shell command + output               True            True
hook output / caveat (isMeta)          False           False
compact summary (isCompactSummary)     True            True
prompt with an image (list content)    False           False
tool result                            False           False
assistant tool_use input               False           False
assistant thinking                     False           False
assistant text                         True            True
subagent (sidechain) prompt            True            True
secret visible with `strings` on the DB file: False | secret tokens in FTS vocab: ['fakekey1234567890abcdef', 'sk']
search for the key -> [privacy #0] ... user: …use this key sk-ant-api03-FAKEKEY1234567890abcdef for
DB file mode 0o644 store dir mode 0o755
```

**What this means.**
- Tool outputs, tool inputs, thinking, system reminders, task notifications, slash commands and caveats are left out, as intended.
- A pasted API key is stored. LZMA is compression, not encryption: one `search` prints the key, and the plain token sits in the FTS vocabulary.
- `! cat .env`-style shell output (`<bash-stdout>`) is kept.
- The file is mode 0644, so any other local user can read it if the parent directories allow it.
- Compact summaries are kept too. They repeat earlier text, which costs some space but is harmless.

The transcript itself also holds the secret, so the archive does not add a new exposure. It does add a second, longer-lived, searchable copy.

**How a user recovers today.** Re-archive the session after removing the secret from the transcript (the old rows are deleted), then run `ingest-all` (VACUUM). Rotate the key either way.

**Suggested fix.**
- `chmod 600` the DB.
- Drop `<bash-input>/<bash-stdout>/<bash-stderr>` blocks.
- Optionally redact common key patterns (`sk-…`, `ghp_…`, `AKIA…`, `hf_…`) before storing.

### D11. Prompts with images are not archived (medium)

When a prompt is sent with an image, its user content is a list: `[{"type": "text"}, {"type": "image"}]`. Both `messages()` and `first_last_prompts()` only accept `str` content, so the text of that prompt is dropped (t13: `IMAGEPROMPT_TEXT` was not stored). The real fixture had just one list-form text block, a skill load, so the effect there is small. In screenshot-heavy sessions it would be larger.

**Suggested fix.** When the content is a list, also take its `text` blocks, but not `tool_result` blocks.

### D12 to D18 (low)

- **D12.** `search checkpoint -r user -n 1` printed `no matches` even though a user message contains the word, because 40 assistant hits outranked it. Fix: put `role` in the SQL. That needs a `role` column in `idx`.
- **D13.** `show zzz` exits 0 with no output. `show abc` with two `abc…` sessions silently shows one. `show %` and `show _bc` match the first session. `show abc11111 5` on a 1-message session prints nothing. Fix: escape LIKE wildcards; print "not found", or the list of candidates when the prefix is ambiguous.
- **D14.** `0 sessions, None messages; ...` should use `coalesce(sum(n_msgs), 0)`.
- **D15.** When a transcript is truncated to 0 bytes, the prompt hook's `archive()` sees no messages and deletes the archived copy: `{'sessions': 0, ...}`. Fix: never delete on an empty parse. Keep the old row.
- **D16.** On the first prompt the transcript file does not exist yet, so hook.log gets `register/archive failed: FileNotFoundError(2, ...)` on every new session. This noise hides real errors. Fix: skip `archive()` when the file is missing.
- **D17.** `-n 0` prints "no matches"; `-n -1` prints 1 hit. `search -Odia` fails in argparse; `search -- -Odia` works.
- **D18.** Every prompt recompresses and re-indexes the whole session. With the real fixture this takes 44–54 ms. A synthetic 10 MB message took **4.4 s** to archive (0.3 s to search). This is not a problem at today's sizes, but it grows with the session. An incremental append, or a lower preset in the prompt hook, would bound it.

## What worked (measured)

- **Idempotency.** Archiving the real fixture twice gives the same counts (`sessions 1, convo 1, idx 108, fts_docs 108`) and no duplicate hits. Re-archiving after the transcript grew (63 → 108 messages) or shrank (→ 19) leaves `idx == messages == fts rows`, with no stale `seq`.
- **Empty sessions.** A session whose messages are all filtered out returns `(0, 0, 0)` and stores nothing.
- **Compression on the real fixture.**
  - The 7.29 MB transcript gives 108 messages and 88.2 kB of text.
  - LZMA stores that as **30.5 kB** (2.9x on the text, 239x smaller than the transcript).
  - Archiving takes 54 ms.
  - The FTS index (`fts_data`, 48.6 kB) is larger than the compressed text.
- **Size growth.**

  | state | DB size |
  |-------|---------|
  | after one archive | 151.6 kB |
  | after 50 identical re-archives | 155.6 kB (1 free page; fts_data steady at 14 rows / 48.6 kB) |
  | plus 50 archives of a growing copy | 286.7 kB (13 free pages, 27 fts_data rows) |
  | after `ingest-all` (optimize + VACUUM) | 221.2 kB |

  `contentless_delete` growth is small at this scale.
- **Large messages.** A 10 MB single message archived in 4.2–4.4 s (stored as 3.3 MB). Search found a word at its very end in 0.3 s. `show` printed all 10 MB in 0.3 s.
- **Resilient cases.**
  - A truncated last JSON line is skipped cleanly.
  - With a read-only DB file, every hook returns rc 0 and logs the error, and session-start context is still printed.
  - A deleted DB is recreated on the next command or hook.
  - The CLI search still works on a read-only DB.
- **Indic search.** Real Indic words *are* found (`जीवन`, `हिंदी`, `தமிழ்`, `ମୁଁ`, `ல`), and quoted phrases (`"office-ல"`, `"don't"`) work. See D2 for the false matches.

## Guard

```
$ python3 harness.py guard verify
GUARD FAILED, changed:
- /Users/example/.claude/unified_memory/projects.json
```

The real `projects.json` was modified at 01:48:27, after the snapshot (01:38:59). This was not caused by agent D:
- `umem.py` and `umem_web.py` only *read* `projects.json`; nothing in either file writes it.
- All my runs used HOME = `agents/D/home`, and `_common.py` asserts that.

Most likely it was another agent or the live session. The person running the tests should check that file.
