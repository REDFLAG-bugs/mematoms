"""G13: what the hook command returns if umem.py is moved / deleted (a natural way to 'turn it off') or half-written during an update.
Claude Code: exit 2 = BLOCKING error (UserPromptSubmit: prompt is blocked and erased; PreToolUse: the Edit/Write call is blocked;
SessionStart / SessionEnd: stderr shown only). Any other non-zero = non-blocking error."""
import os, subprocess, sys

box = os.environ["UMEM_SANDBOX"]
missing = os.path.join(box, "work", "moved_away", "umem.py")
p = subprocess.run([sys.executable, missing, "prompt"], input='{"prompt":"hi"}', capture_output=True, text=True)
print(f"umem.py missing      -> exit {p.returncode}; stderr: {p.stderr.strip()[:150]}")
broken = os.path.join(box, "work", "half_written_umem.py")
src = open(os.path.join(os.environ["HOME"], ".claude/hooks/umem/umem.py")).read()
open(broken, "w").write(src[: len(src) // 2])
p = subprocess.run([sys.executable, broken, "prompt"], input='{"prompt":"hi"}', capture_output=True, text=True)
print(f"umem.py half-written -> exit {p.returncode}; stderr tail: {p.stderr.strip().splitlines()[-1][:150]}")
p = subprocess.run(["/usr/bin/python3", "-c", "import sys; sys.exit(0)"], capture_output=True)
print("for reference /usr/bin/python3 present -> exit", p.returncode)
