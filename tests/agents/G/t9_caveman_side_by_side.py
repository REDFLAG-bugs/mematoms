"""G9: run the caveman plugin hooks (read-only copy in ~/.claude/plugins/cache, executed with the SANDBOX HOME and CLAUDE_CONFIG_DIR,
so their flag files land in the sandbox) next to umem for the same SessionStart / UserPromptSubmit input. Shows what each adds
to the context and the combined size. Claude Code runs hooks of one event in parallel and merges their additionalContext
(order not guaranteed: unverified)."""
import json, os, subprocess, time
from common import run, hook_input, HOME

NODE = "/Users/example/.nvm/versions/node/v24.21.0/bin/node"
PLUG = "/Users/example/.claude/plugins/cache/caveman/caveman/4.0.1"
assert os.environ["CLAUDE_CONFIG_DIR"].startswith(HOME)
env = dict(os.environ, CLAUDE_PLUGIN_ROOT=PLUG)


def node(script, data, *args):
    t = time.time()
    p = subprocess.run([NODE, os.path.join(PLUG, "src/hooks", script), *args], input=json.dumps(data), capture_output=True, text=True,
                       env=env, timeout=30, cwd=os.path.join(os.environ["UMEM_SANDBOX"], "work"))
    return p.returncode, p.stdout, p.stderr, (time.time() - t) * 1000


def ctx(out):
    try:
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]
    except Exception:  # noqa
        return out


ss = hook_input("SessionStart", sid="g-cave-1", source="startup")
rc, out, err, ms = node("caveman-activate.js", ss)
c_ss = ctx(out)
u = run("session-start", ss)
u_ss = ctx(u["out"])
print(f"SessionStart: caveman rc={rc} {ms:.0f} ms, {len(c_ss)} chars | umem rc={u['rc']} {u['ms']:.0f} ms, {len(u_ss)} chars | "
      f"total {len(c_ss) + len(u_ss)} chars")
print("caveman SessionStart head:", c_ss[:300].replace("\n", " / "))
print("caveman stderr:", err[:200])

for prompt in ("write the handoff document for the team in plain English", "/caveman off", "normal mode please"):
    up = hook_input("UserPromptSubmit", sid="g-cave-1", prompt=prompt)
    rc, out, err, ms = node("caveman-mode-tracker.js", up)
    u = run("prompt", up, env={"UMEM_EARLY_HANDOFF": "0"})
    print(f"\nprompt {prompt!r}: caveman rc={rc} {ms:.0f} ms adds {len(ctx(out))} chars | umem {u['ms']:.0f} ms adds {len(ctx(u['out']))} chars")
    print("  caveman:", ctx(out)[:400].replace("\n", " / "))
    print("  umem   :", ctx(u["out"])[:160].replace("\n", " / "))

print("\numem summariser prompt style line:")
import umem
print("  ", [l for l in umem.PROMPT.splitlines() if "caveman" in l.lower()])
