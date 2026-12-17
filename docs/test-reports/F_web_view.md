# Agent F: web view (umem_web.py + umem_web.html)

Tester: agent F. Date: 2026-10-29. Sandbox: `$S/agents/F` (S = `/private/tmp/claude-502/-Users-example-LID/00000000-0000-0000-0000-000000000001/scratchpad/umem_sandbox`).
Every test is in `$S/tests/F/` and runs through the harness: `python3 $S/harness.py py F $S/tests/F/<file>`.
Servers were started only with `harness.py web F <port>` on ports 8801-8809 and stopped by the tests. The user's real server on 8791 was not running, so there was nothing to compare against.
The code under `$S/src` was not changed. Python is 3.9.6 (CommandLineTools). Node 24 runs the page's own JavaScript against a fake DOM.

## Summary

| id | finding | severity | reproduced | test file |
|----|---------|----------|------------|-----------|
| F1 | One client that does not read its answer freezes the whole server, because the reply is written while the global lock is held | medium | yes | t09_stuck_client.py |
| F2 | Each graph rebuild (3.4 s with 200 sessions) blocks every other request, the static page too. Any DB write (every prompt of any live session) forces a rebuild | medium | yes | t04_perf.py |
| F3 | When another process locks the DB, every request hangs for 30 s and then returns 500. The page stays on "loading…" | medium | yes | t07_db_states.py, t08_frontend.py |
| F4 | The Host header is not checked, so a DNS-rebinding page can read every conversation. CORS itself is fine | medium | yes (server side) | t02_origin_host_bind.py |
| F5 | The handoff arrow is missing and the sequence order is reversed while the replacement session is live but not yet archived (timestamp format mismatch) | medium | yes | t06_graph_logic.py |
| F6 | If the d3 CDN cannot be reached, the whole page fails: no graph and no search. There is no SRI integrity hash | medium | yes | t08_frontend.py |
| F7 | The graph grows quadratically: 800 sessions give 6.7 MB of JSON and 79k links, downloaded and fully redrawn every 15 s. Old force simulations are never stopped | medium | yes | t04_perf.py, t08_frontend.py |
| F8 | XSS: search hits put `session.slice(0,8)` and `role` into the HTML without escaping, and esc() does not escape quotes. A crafted session id plus message text gives `<img onerror>` | low | yes (spec tokenizer) | t03_xss.py |
| F9 | The "live" dot stays on after the session's process dies, until some unrelated DB write | low | yes | t05_cache.py |
| F10 | TF-IDF never draws a topic arc with exactly 2 sessions, or between identical sessions when only 2 exist. One session gets no top terms | low | yes | t06_graph_logic.py |
| F11 | Bad params give 500 with a raw Python message and no Content-Type. The page cannot handle any error (unhandled promise rejection) | low | yes | t01_endpoints.py, t08_frontend.py |
| F12 | Side panel: slow and fast clicks can show the wrong session; opening from a search hit gives no way back to earlier messages; `count` has no upper limit (12.3 MB in one reply) | low | yes | t08_frontend.py, t09_stuck_client.py |
| F13 | A GET on a missing DB silently creates a new empty DB, so the read-only view writes files | low | yes | t07_db_states.py |
| F14 | (harness, not umem) `harness.py web` prints a pid even when the port is busy and the server dies at once | low | yes | t09_stuck_client.py |

## Findings

### F1. A non-reading client freezes the server (medium)
**What I did.** I archived a 4000-message session. A raw socket asked for `/api/session?id=t09-big-session&count=100000000` and then never read the answer. While it was stuck I requested `/` and `/api/graph`.
**What happened.**
```
whole big session in one response: 12.3 MB in 83 ms
while a client is not reading: GET / -> no answer within 8 s (server frozen)
while a client is not reading: GET /api/graph -> no answer within 8 s (server frozen)
after the stuck client disconnects  GET / -> 200 1.1 ms
```
**Why it matters.** `do_GET` calls `self.send(...)`, and with it `wfile.write`, inside `with _lock:`. The socket has no timeout. A big reply to a client that has stopped reading blocks forever and holds the lock, so every other tab and request hangs. That client can be a suspended `curl | less`, a paused process or any local program.
**How a user recovers today.** Close the client that is stuck. If you cannot find it, kill the web server and start it again (`python3 ~/.claude/hooks/umem/umem_web.py`).
**Suggested fix.** Build the body inside the lock and write it after the lock is released. Set `timeout = 30` on the handler class. Cap `count`, for example at 500.

### F2. Graph rebuilds block everything and happen very often (medium)
**What I did.** I made 200 synthetic sessions (140,359 messages, 59.4 MB of text, 49 MB DB) and timed `/api/graph` cold, warm, and after one write to the `live` table (the prompt hook makes this write on every prompt). While the cold build ran I requested `/` 0.2 s after it started.
**What happened.**
```
/api/graph cold: 200 3405 ms, 0.49 MB JSON, 200 nodes, links {'topic': 698, 'sequence': 188, 'files': 4212}; rss now 144 MB
GET / sent 0.2 s after the graph request waited: 3201 ms (static page, blocked by the global lock)
/api/graph warm (cached): 6.5 ms
/api/graph after ONE live-table write (cache invalidated): 3328 ms; rss 149 MB
```
**Why it matters.** The cache key is the DB file's mtime, so any write (prompt, file edit, archive) throws the whole graph away. A rebuild decompresses every session again. While a Claude session is active, almost every 15-second poll pays 3.4 s, and search, session reading and even the HTML page wait behind it.
**How a user recovers today.** Wait. No setting exists for this.
**Suggested fix.** Cache the TF-IDF vectors per session, keyed by `sessions.archived`, so that only changed sessions are recomputed. Keep the `live` part out of the expensive cache. Use the lock only around the cache update, not around whole requests (a sqlite connection per request is already thread-safe).

### F3. A locked DB makes everything hang for 30 s (medium)
**What I did.** Another process held `BEGIN EXCLUSIVE` on the DB for 40 s. This is the same lock that `ingest-all`'s `VACUUM` or a long archive takes.
**What happened.**
```
/api/graph -> 500 after 30.4 s, body b'database is locked'
GET / (static page) sent 1 s later -> 200 after 29.4 s
```
On a 500 the page does not recover (t08, mode `graph500`):
```
"stats_text": "(never set: still shows the HTML default 'loading…')",
"errors": ["unhandledRejection: SyntaxError: Unexpected token 'd', \"database is locked\" is not valid JSON"]
```
**Why it matters.** `sqlite3.connect(DB, timeout=30)` waits 30 s while holding the global lock. During that time even the static page cannot load. Afterwards the page shows "loading…" with no message.
**How a user recovers today.** Wait for the other job to finish, then reload the tab.
**Suggested fix.** Open the DB read-only with a short timeout in the web server, for example `file:...?mode=ro` with timeout 2 s. Return 503 with a JSON error. In `load()`, check `r.ok` and show "archive busy, retrying". WAL mode would let reads continue during writes, but VACUUM still blocks.

### F4. No Host-header check (DNS rebinding); CORS is fine (medium)
**What I did.** I sent requests with a cross-origin `Origin`, `Origin: null`, and `Host: evil.example:<port>`. I checked the bound address with lsof.
**What happened.**
```
Python  5325 ...  TCP 127.0.0.1:8802 (LISTEN)
cross-origin Origin                        -> 200, 677 bytes, CORS headers: none
DNS-rebinding: Host evil.example           -> 200, 677 bytes, CORS headers: none
rebinding + Origin same as Host            -> 200, 677 bytes, CORS headers: none
preflight OPTIONS -> 501
```
**Why it matters.** The server listens only on 127.0.0.1, which is good. A normal malicious page can send a GET to `127.0.0.1:8791` but cannot read the answer, because no `Access-Control-Allow-Origin` header is sent. That is the correct default, so the server does not need CORS headers and must never add `*`. A DNS-rebinding page (evil.example first resolves to the attacker, then to 127.0.0.1) is same-origin from the browser's point of view, so it can read `/api/graph`, `/api/search` and `/api/session`, which means every archived conversation. The server accepts any Host. Any local process or user on the Mac can read the data too, because there is no token.
**How a user recovers today.** Stop the server when you are not using it.
**Suggested fix.** Reject requests whose `Host` is not `127.0.0.1:<port>` or `localhost:<port>` (answer 421 or 403). As an option, also require a random token in the URL, printed at start-up. Add `X-Content-Type-Options: nosniff` and a CSP.

### F5. Handoff arrow missing for a live, not yet archived replacement session (medium)
**What I did.** One archived session `old`, a handoff at `2026-10-29 10:00:00`, and the replacement session `new-live`, which so far exists only in the `live` table (it started 10:00:05).
**What happened.**
```
node first values: {'old': '2026-10-29T09:00:00', 'new-live': '2026-10-29 10:00:05'}
links: [('sequence', 'new-live', 'old')]
after the replacement session is archived: [('sequence', 'old', 'new-live'), ('handoff', 'old', 'new-live')]
```
**Why it matters.** Archived timestamps use `T`. Live rows use a space (`now()`), and `' ' < 'T'`. The comparison `first >= ts.replace(" ", "T")` therefore fails for the session the handoff just opened, and the sort puts it before the older session. This is exactly the moment the user wants to see the handoff arrow.
**How a user recovers today.** The arrow appears once the new session is archived (at its own handoff or session end).
**Suggested fix.** Normalise `first`/`last` to one format in `build_graph`, for example `.replace(" ", "T")[:19]` on live rows.

### F6. d3 from the CDN: offline means a dead page, and there is no SRI (medium)
**What I did.** I ran the page script without `d3` defined, which is what happens offline or when cdnjs is blocked.
**What happened.**
```
script tags: ['<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js">']
integrity attribute present: False | local fallback for d3: False
--- nod3
 "script_error": "ReferenceError: d3 is not defined",
 "stats_text": "(never set: still shows the HTML default 'loading…')",
 "search_handler_attached": false,
```
**Why it matters.** The script stops at `d3.scaleOrdinal`, so the stats, the graph and the search box all stop working, although only the graph needs d3. The view of a local archive therefore needs internet. Without an `integrity=` hash, a compromised CDN file would run with access to the full archive.
**How a user recovers today.** Reconnect to the internet and reload. The CLI `umem.py search/show` keeps working offline.
**Suggested fix.** Serve a local copy of d3 (`/d3.min.js`, about 280 kB) or add `integrity` plus a local fallback. Wire up search and stats before any d3 call, so they work without the graph.

### F7. Graph size grows quadratically and the page redraws everything every 15 s (medium)
**What I did.** 800 smaller sessions, each touching 3 of 40 files. In node I counted the simulations created over 30 resize callbacks plus 4 poll cycles.
**What happened.**
```
/api/graph cold: 200 3432 ms, 6.68 MB JSON, 800 nodes, links {'topic': 9876, 'sequence': 788, 'files': 68621}; rss now 203 MB
"simulations_created": 34, "simulations_stopped": 0
calls to .stop() on old simulations: 0
```
**Why it matters.** "Same files" links are made for every pair of sessions that edited the same file. A file that every session edits (decisions.md, CLAUDE.md) gives n² links. The page downloads the full JSON every 15 s even when nothing changed. Each draw creates a new d3 simulation and never stops the old one, which keeps ticking on removed nodes until its alpha decays. A window drag (many ResizeObserver callbacks) starts dozens at once. I found no endless ResizeObserver loop: the svg is absolutely positioned and the aside has a fixed width, so drawing does not change the observed size. That part is reasoned, not run in a real browser.
**How a user recovers today.** Close the tab when you do not need it. With many sessions the tab becomes slow.
**Suggested fix.** Call `sim?.stop()` at the start of `draw`. Debounce the ResizeObserver. Send an ETag or `built` stamp and skip the redraw when unchanged. Cap file links (ignore files touched by more than k sessions, or link only consecutive sessions per file). Cap topic links per node.

### F8. XSS through unescaped fields in search hits; esc() does not escape quotes (low)
**What I did.** I archived payloads in the message text, project name (quotes, `<img onerror>`), cwd (`<svg onload>`), live task and handoff reason/request/path. The page's own JS rendered the side panel and search results. I parsed the output with a WHATWG-style tokenizer (`_html5tok.py`), because Python's html.parser does not tokenize broken markup the way a browser does.
**What happened.** Every escaped context is safe: the session panel shows `Proj "q" 's &lt;img src=x onerror=alert("p1")&gt;`, `/tmp/&lt;svg onload=…&gt;`, `task &lt;img …&gt;`, and "none" dangerous elements in all session panels. The search list builds `${h.role} · ${h.session.slice(0, 8)}` without escaping. A session id starting with `<img x="` opens a quoted attribute. esc() leaves `"` alone, so a quote in the message snippet closes it:
```
<img x="</span><br>…zzqxpayload " src=x onerror=alert("t4") data-x=1…</div>
search_html: [('img', [('x', '</span><br>…zzqxpayload '), ('src', 'x'), ('onerror', 'alert("t4")'), ...])]
```
**Why it matters.** Low today: session ids come from Claude (UUIDs) or from transcript file names under `~/.claude/projects`, and whoever can write there already owns the account. The risk is that esc() is only safe in text contexts. One future `title="${esc(x)}"` would turn any conversation text into script. d3 `.text()` (atom labels and tooltips) is safe.
**How a user recovers today.** Nothing to do now. Do not ingest transcripts with odd file names.
**Suggested fix.** Make esc() also escape `"` and `'`, and apply it to `h.session` and `h.role`. Better: build nodes with `textContent`.

### F9. Stale "live" dot after the process dies (low)
**What I did.** I added a live row whose pid belonged to a `sleep`, killed the sleep, and polled.
**What happened.**
```
process 11046 killed; pid_alive now = False
  poll 1: graph still says live=True (built 2026-10-29 01:47:51, 2.1 ms)
  poll 3: graph still says live=True ...
after an unrelated DB write: live=False (rebuilt 2026-10-29 01:47:55)
```
**Why it matters.** `pid_alive` runs only during a rebuild, and the cache key (`mtime`, `count`, `max(last_seen)`) does not change when a process dies. A crashed session or a closed terminal keeps its spinning electrons.
**How a user recovers today.** Any later prompt in any session fixes it. You can also restart the server.
**Suggested fix.** Recompute `live` on every request (cheap: one `os.kill(pid, 0)` per live row) outside the cached part.

### F10. TF-IDF edge cases (low)
**What happened** (t06):
```
1 session: ({'only': []}, [])
2 near-identical sessions (10 of 11 words shared): ({'s1': ['vocabulary'], 's2': ['streaming', 'latency']}, [])
2 identical sessions: ({'s1': [], 's2': []}, [])
same 2 + 1 unrelated session: (..., [('s1', 's2', 0.457)])
stopword-only + empty-text sessions: s2 → [] ; the empty-text session is not archived at all (no node)
```
**Why it matters.** A word that occurs in every session is dropped (`df[w] < n`). With n = 2, any shared word is in both sessions, so two sessions can never share a topic. A new user with 2 sessions sees no topic arcs. A single session gets no chips. Nothing crashes.
**How a user recovers today.** It goes away once there are 3 or more different sessions.
**Suggested fix.** Use smoothed IDF, `log((1+n)/(1+df)) + 1`, and keep words with df = n.

### F11. Bad params give 500 with a raw message; the page has no error handling (low)
**What happened** (t01):
```
no id              /api/session                    -> 500  ctype=-  body="'id'"
empty id           /api/session?id=                -> 500  body="'id'"
start non-numeric  ...&start=abc                   -> 500  body="invalid literal for int() with base 10: 'abc'"
count non-numeric  ...&count=1e3                   -> 500
start negative     ...&start=-5&count=7            -> 200 (returns seq 0-1, "start": -5)
count negative     ...&count=-1                    -> 200 messages []
start/count huge   20-digit numbers                -> 200 (no error)
id prefix          ?id=00000001                    -> 200 total 0   (the CLI accepts prefixes, the API does not)
bad FTS ("abc, AND, (a, *, <>, nosuchcol:x)       -> 200 {"error": "...", "hits": []}   (good)
HEAD/POST/OPTIONS/PUT/DELETE                       -> 501 (http.server default; fine)
```
The 500 replies have no Content-Type or Content-Length. Every `fetch(...).json()` in the page throws on them (see F3).
**How a user recovers today.** Reload the page.
**Suggested fix.** Return 400 with a JSON error for missing or non-numeric params, clamp `start`/`count`, and check `r.ok` in the page.

### F12. Side-panel races and paging (low)
**What happened** (t08):
```
race:   "clicked_last": "t08-second-session", "panel_shows": "00000000-0000-0000-0000-000000000001"
paging: after_hit_click {"first_msg_shown": "50", "controls": null}
        first_open {"msgs": 60, "more": ["Load more (48 left)"]} → after_load_more {"msgs": 108, "more": null}   (correct)
```
If the user clicks atom A (slow reply) and then atom B, the panel ends up showing A. A late "Load more" can also be appended into a search-result panel. Opening a session from a search hit starts at `seq-2` with no "load earlier" button. `count` has no upper limit: one call returned the whole 4000-message session, 12.3 MB.
**How a user recovers today.** Click the atom again. To see earlier messages, click the atom itself, not the search hit.
**Suggested fix.** Keep a request counter and ignore replies that are not the latest. Add a "Load earlier" button. Cap `count` on the server.

### F13. Reading a missing DB creates it (low)
```
DB missing: /api/graph -> 200 {"nodes": [], ... "db_mb": 0.07}
DB file re-created by a GET request: True (69632 bytes)
DB corrupt: /api/graph -> 500 body='file is not a database'  (page itself still 200)
```
The view calls `umem.db()`, which runs `CREATE TABLE IF NOT EXISTS`, so a typo'd HOME or an unmounted volume quietly gets a new empty archive, and the page shows "0 sessions" with no warning. **Recovery:** delete the empty file and fix the path. A corrupt DB needs to be restored from backup or rebuilt with `umem.py ingest-all`. **Fix:** open read-only in the web server and show "no archive at <path>".

### F14. Harness note: port already in use (low, harness only)
`harness.py web F 8808` while 8808 was busy printed `13750`, but that process was dead after 1 s with `OSError: [Errno 48] Address already in use` in web.log, and web.log is overwritten on every start. umem_web.py itself prints a clear traceback, so this only affects the harness.

## What worked (with timings)
- **Path traversal is not possible.** There is no file serving, only a fixed route table: `/../../etc/passwd`, `/%2e%2e/...`, `/umem.py`, `/umem_web.py`, `/..%2fumem.py`, `/index.html` all return 404 in about 1 ms.
- **Bad FTS syntax** comes back as a JSON `error`, not a crash. The page shows it escaped.
- **Bound to 127.0.0.1 only** (lsof). Cross-origin pages cannot read replies, because no CORS header is sent.
- **Escaping in all text contexts** (message text, project, cwd, task, handoff path/reason/request, top terms) held for `<script>`, `<img onerror>`, `</div>` break-outs, `${...}` and backticks. Template literals are not re-evaluated.
- **Cache invalidation** for archives: a newly archived session appears on the next request, and a deleted one disappears.
- **Long session paging** with "Load more" is correct (60 → 108, button removed).
- A query longer than 64 KB gets 414 from http.server.
- **Timings** (sandbox, M-series Mac):

| request | 200 sessions / 140k msgs | 800 sessions / 48k msgs |
|---|---|---|
| /api/graph cold | 3405 ms, 0.49 MB | 3432 ms, 6.68 MB |
| /api/graph cached | 6.5 ms | 56 ms |
| /api/search (word / 3 ORs / prefix) | 290 / 279 / 323 ms | 26 / 22 / 48 ms |
| /api/session page of 60 | 11-12 ms (1500-msg session) | 2-3 ms |
| server RSS start → end | 24 → 156 MB | 23 → 207 MB |

Real 108-message session: graph 7-12 ms, session page 3 ms, NEAR() search 10 ms.

## Guard
```
$ python3 $S/harness.py guard verify
guard OK: real files unchanged
```

## Test files (`$S/tests/F/`)
`_web.py` (helpers: start/stop via harness, raw requests), `_html5tok.py` (spec tokenizer), `render_page.js` and `frontend_cases.js` (the page's real script in node with a fake DOM), and `t01_endpoints.py` … `t09_stuck_client.py`. `t04_perf.py` takes `[N] [max_msgs]` (I ran `200` and `800 100`). `t07_db_states.py` takes `[lock_seconds]`. t04 and t07 move the sandbox DB aside and restore it. t03, t05, t08 and t09 remove the rows they add.
Side note for the archive owner: after t09 archived and deleted a 12 MB session, the sandbox DB stayed at 2.56 MB for 108 messages, because nothing is vacuumed after a delete.
