"""E14: claude_pid() walks up the process tree and accepts a process whose command matches /claude and does NOT contain
the token "-p". An interactive session started with a prompt that contains " -p " (for example the replacement session
that handoff() opens with the user's request inside the prompt) is rejected, and the walk goes on to an outer process.
We build a fake process tree: <work>/fakebin/claude (a shell script) -> python that calls umem.claude_pid()."""
from ecommon import *

fb = os.path.join(SANDBOX_HOME, "..", "work", "fakebin")
os.makedirs(fb, exist_ok=True)
fake = os.path.join(fb, "claude")
open(fake, "w").write('#!/bin/sh\n"$PY" -c "import umem,os; print(os.getppid(), umem.claude_pid())"\n')
os.chmod(fake, 0o755)
env = dict(os.environ, PY=sys.executable)


def run(*args):
    out = subprocess.run([fake, *args], capture_output=True, text=True, env=env).stdout.split()
    parent, found = out
    who = subprocess.run(["ps", "-o", "command=", "-p", found], capture_output=True, text=True).stdout.strip() if found != "None" else ""
    return f"fake claude pid={parent}  claude_pid()={found}  {'(the fake claude: correct)' if parent == found else '-> ' + (who[:60] or 'None')}"


show("claude 'fix the tokenizer'", run("fix the tokenizer"))
show("claude 'run umem.py search -p LID wer'", run("run umem.py search -p LID wer"))
req = ("Continue the previous session's work in LID. Read the handoff /x.md ... Then carry out this request from the user, "
       "which they sent to the previous session: “grep -p the logs”")
show("handoff-opened session whose carried request contains -p", run(req))
show("long prompt (3000 chars) then -p at the end", run("x" * 3000 + " -p"))
