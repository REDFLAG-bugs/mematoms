# Global instructions for coding-agent sessions (all directories)

## Unified memory (MemAtoms — `~/.claude/unified_memory/`)
- At session start, a hook injects this project's latest handoff, recent decision headings, memory pointer, recent sessions, and recently active projects. Treat that as starting state; verify anything live (jobs, files, remote hosts) before reporting it.
- Store: `~/.claude/unified_memory/` — `conversations.db` (compressed conversations + FTS5 index), `PROJECTS.md` (all projects, newest first), `projects/<project>/` (`handoffs/`, `raw/`, `sessions.log`, `notes.md`), `projects.json` (registered roots with custom doc paths).
- Past conversations across all connected agents are archived compressed and searchable:
  - `/usr/bin/python3 ~/.claude/hooks/umem/umem.py search "query" [-p project-substring] [-r user|assistant] [-n 10]`
  - `/usr/bin/python3 ~/.claude/hooks/umem/umem.py ask "question" [--no-model]`
  - `/usr/bin/python3 ~/.claude/hooks/umem/umem.py recall <project> [words]`
  - `/usr/bin/python3 ~/.claude/hooks/umem/umem.py show <session-id-prefix> [start] [count]`
  Search the archive before asking the user something they may have answered in an earlier session.
- Context control (Claude Code): every prompt carries a context meter. Near the threshold, you are shown the numbers once; nothing moves automatically (`confirm_new_session: true`). `++` (optionally with a request) shows the numbers and holds the request; `++ok` writes the handoff and continues in a fresh session; `++no` cancels.
- Concurrent sessions: each prompt lists other live sessions with their current task and recently edited files. Their work is theirs: never report their results or jobs as this session's, never act on their tasks unless asked, and re-read any file another live session edited before changing it.
- Web view: http://127.0.0.1:8791 (`sh ~/Documents/memory-atoms/scripts/start-web.sh`).
- Before ending substantial work, record state, decisions (`###` headings with what / why / numbers / files / revert), and open items in the project's decisions file or `notes.md`.
