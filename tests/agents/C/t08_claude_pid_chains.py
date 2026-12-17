"""claude_pid() with simulated parent chains (fake `ps` + fake os.getppid). Nothing is killed: only the pid
that WOULD be passed to `kill -TERM` is printed."""
import sys, os, subprocess; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
real_run = subprocess.run

def with_chain(chain):
    """chain: list of (pid, command) from the hook's parent upwards; last one's parent is launchd (1)."""
    table = {pid: (chain[i + 1][0] if i + 1 < len(chain) else 1, cmd) for i, (pid, cmd) in enumerate(chain)}
    table[1] = (0, "/sbin/launchd")
    def fake_run(argv, **kw):
        if argv[0] == "ps":
            pid = int(argv[-1])
            out = f"{table[pid][0]:5d} {table[pid][1]}\n" if pid in table else ""
            return subprocess.CompletedProcess(argv, 0, out, "")
        return real_run(argv, **kw)
    umem.subprocess.run, umem.os.getppid = fake_run, (lambda: chain[0][0])
    try:
        pid = umem.claude_pid()
    finally:
        umem.subprocess.run, umem.os.getppid = real_run, os.getppid
    return pid, (table[pid][1] if pid in table else None)

SH = (100, "/bin/sh -c /usr/bin/python3 /Users/u/.claude/hooks/umem/umem.py precompact")
cases = {
  "1 normal: hook <- sh <- claude <- zsh <- login": [SH, (200, "claude"), (300, "-zsh"), (400, "login -pf u")],
  "2 claude via node": [SH, (200, "node /opt/homebrew/bin/claude --resume"), (300, "-zsh")],
  "3 claude as versioned native binary": [SH, (200, "/Users/u/.local/share/claude/versions/2.1.3"), (300, "-zsh")],
  "4 headless 'claude -p' run from an interactive session's Bash tool": [SH, (200, "claude -p summarise this"), (250, "/bin/zsh -c source ~/.claude/shell-snapshots/x.sh && ./run_batch.sh"), (300, "claude"), (400, "-zsh")],
  "5 headless 'claude --print' (long flag)": [SH, (200, "claude --print --model sonnet"), (300, "-zsh")],
  "6 hook run by hand from a Claude session's Bash tool (testing)": [(150, "/bin/zsh -c python3 umem.py precompact < x.json"), (300, "claude --dangerously-skip-permissions"), (400, "-zsh")],
  "7 non-claude process whose path ends in /claude": [SH, (200, "/usr/bin/python3 /Users/u/bin/claude"), (300, "-zsh")],
  "8 wrapper depth > 6 (sh <- timeout <- env <- bash -lc <- uv run <- caffeinate <- claude)": [SH, (110, "timeout 600 x"), (120, "env A=1 x"), (130, "bash -lc x"), (140, "uv run x"), (150, "caffeinate -i x"), (200, "claude"), (300, "-zsh")],
  "9 no claude in chain (hook run from a plain terminal)": [(150, "-zsh"), (160, "login -pf u")],
  "10 'claude -c -p' and 'claude -pc'": [SH, (200, "claude -pc hi"), (300, "-zsh")],
}
for name, chain in cases.items():
    pid, cmd = with_chain(chain)
    print(f"{name:85} -> {pid} {cmd!r}")

print("\nREAL process tree (read-only ps; nothing killed): what claude_pid() returns when this test runs under Claude Code's Bash tool:")
pid = umem.claude_pid()
cmd = real_run(["ps", "-o", "pid=,user=,command=", "-p", str(pid)], capture_output=True, text=True).stdout.strip() if pid else None
print(f"  claude_pid() = {pid}: {cmd}")
p = os.getppid(); chain = []
for _ in range(8):
    o = real_run(["ps", "-o", "ppid=,command=", "-p", str(p)], capture_output=True, text=True).stdout.strip()
    if not o: break
    chain.append(f"{p}: {o.partition(' ')[2][:90]}"); p = int(o.partition(' ')[0])
print("  chain from this test upward:\n   " + "\n   ".join(chain))
