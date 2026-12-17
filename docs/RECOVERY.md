# When something goes wrong — what can break and how to recover

Every hook is written so that it cannot block or crash a Claude session: on any problem it exits quietly and writes a line to
`~/.claude/unified_memory/hook.log`. Start there:

```sh
tail -20 ~/.claude/unified_memory/hook.log
```

## 1. Turn things off quickly

| You want to… | Do this |
|---|---|
| Stop all memory hooks for one session | start it with `UMEM_OFF=1 claude` |
| Stop early handoffs but keep everything else | `UMEM_EARLY_HANDOFF=0 claude`, or set `handoff_at` and `long_task_at` to `1.01` in `projects.json` |
| Keep handoffs but never close the old session | `UMEM_KILL=0 claude` |
| Turn off every hook of every tool for now | add `"disableAllHooks": true` to `~/.claude/settings.json` (remove it later) |
| Remove Memory Atoms | `sh scripts/uninstall.sh` (keeps your data) or `sh scripts/uninstall.sh --purge` (deletes it) |

Do **not** restore an old `settings.json` backup wholesale: it may predate plugins or settings you added later. Remove only the entries
that mention `umem/umem.py` (that is what `uninstall.sh` does).

## 2. Problems and fixes

| What you notice | Likely cause | How to recover |
|---|---|---|
| New sessions start without the project's memory | `projects.json` has a mistake, or the project root is not what you expect | `python3 -m json.tool ~/.claude/unified_memory/projects.json`; check `hook.log`; roots must be absolute paths (`~/…` is fine) |
| A prompt was blocked with "Moving to a new session" but no window appeared | Terminal automation is not allowed, or the handoff is still being written (about a minute) | Wait a minute; check `hook.log` for `new … session rc=`; allow Terminal/iTerm under System Settings → Privacy & Security → Automation; or open a new session yourself and say "continue from <handoff path>" |
| The old session closed but the new window is missing | osascript failed after the handoff was written | The handoff path is in `hook.log`; start `claude` in the project and say "continue from <path>" |
| Handoffs happen too early or too late | Wrong context window for your model | Set `context_windows` in `projects.json` (or `UMEM_WINDOW=200k claude`) |
| "this terminal cannot open a new session" note | You are in VS Code, ssh, tmux or another terminal app | Expected. Start a fresh session yourself, or type `++ <request>` to get a handoff file you can continue from |
| Search finds nothing / odd results | Index out of date or damaged | `python3 ~/.claude/hooks/umem/umem.py rebuild-index` (rebuilds from the stored conversations; no transcripts needed) |
| The archive misses recent sessions | Sessions are archived at the end, at handoffs and at most every 2 minutes while you work | `python3 ~/.claude/hooks/umem/umem.py ingest-all` |
| `database is locked` in `hook.log` | Two tools wrote at the same moment | Nothing to do; the next prompt retries. If it repeats, stop the web view and run `ingest-all` |
| The database is damaged | Disk problem or a killed copy | Move it away (`mv conversations.db conversations.db.broken`), run `ingest-all`. Sessions whose transcripts were already deleted by Claude Code's clean-up are only in the old file; keep it |
| Web view does not load | Server not running, or another app uses port 8791 | `sh scripts/start-web.sh` (or `start-web.sh 8792`); check `~/.claude/unified_memory/web.log`. Stop: `sh scripts/stop-web.sh` (PID file `web.pid`) |
| Web view says "forbidden host" | You opened it by a name other than `127.0.0.1` / `localhost` | Use http://127.0.0.1:8791 |
| Another session's task looks wrong in your session | It shows that session's last prompt, not a full description | Ignore it; it is information only |
| Every prompt or edit is refused | A hook command exits with code 2 (should not happen with the guarded commands) | Add `"disableAllHooks": true`, then fix or remove the `umem` entries in `settings.json` |

## 3. Data left on disk

| Path | Contents | Safe to delete? |
|---|---|---|
| `~/.claude/unified_memory/conversations.db` | Compressed conversations, search index, session registry | Yes; you lose the archive (rebuild what still has transcripts with `ingest-all`) |
| `~/.claude/unified_memory/projects/<project>/raw/*.txt.xz` | Conversation text saved at each handoff | Yes |
| `<project>/…/handoffs_auto/AUTO_HANDOFF_*.md` or `~/.claude/unified_memory/projects/<project>/handoffs/` | Handoff files | Yes, after you no longer need them |
| `~/.claude/unified_memory/hook.log` | Error and event log | Yes |
| `~/.claude/settings.json.bak_*` | Settings backups made by the installer | Yes, once things work |
