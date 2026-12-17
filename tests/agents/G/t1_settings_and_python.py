"""G1: read-only audit of the REAL settings.json hooks block + the caveman plugin hooks; python / sqlite compatibility.
Reads only; writes nothing outside the sandbox."""
import ast, json, os, shlex, sqlite3, subprocess, sys

REAL = "/Users/example"
settings = json.load(open(f"{REAL}/.claude/settings.json"))  # raises if invalid JSON
print("settings.json: valid JSON")
print(f"disableAllHooks in settings: {settings.get('disableAllHooks')!r}")
rows = []
for event, groups in settings.get("hooks", {}).items():
    for g in groups:
        for h in g.get("hooks", []):
            rows.append(("user settings", event, g.get("matcher", ""), h.get("command"), h.get("timeout")))
plugin = json.load(open(f"{REAL}/.claude/plugins/cache/caveman/caveman/4.0.1/.claude-plugin/plugin.json"))
for event, groups in plugin.get("hooks", {}).items():
    for g in groups:
        for h in g.get("hooks", []):
            rows.append(("caveman plugin", event, g.get("matcher", ""), h.get("command")[-70:], h.get("timeout")))
for r in rows:
    print(f"{r[0]:15s} {r[1]:17s} matcher={r[2]!r:28s} timeout={r[4]!s:4s} {r[3]}")
    if r[0] == "user settings":
        parts = shlex.split(r[3])
        print(f"{'':15s}   paths exist: " + ", ".join(f"{p}={os.path.exists(p)}" for p in parts if p.startswith('/')))

# how many times is the umem prompt hook registered (dedup question)?
prompt_cmds = [r for r in rows if r[1] == "UserPromptSubmit"]
print(f"UserPromptSubmit registrations: {len(prompt_cmds)} ({sum('umem.py prompt' in r[3] for r in prompt_cmds)} umem, "
      f"{sum('caveman' in r[3] for r in prompt_cmds)} caveman)")

# other places a hook can come from
for p in [f"{REAL}/.claude/settings.local.json", f"{REAL}/LID/.claude/settings.json", f"{REAL}/LID/.claude/settings.local.json",
          f"{REAL}/LID/codemix/.claude/settings.json", f"{REAL}/LID/codemix/.claude/settings.local.json",
          "/Library/Application Support/ClaudeCode/managed-settings.json", f"{REAL}/LID/.claude/hooks",
          f"{REAL}/.claude/remote-settings.json"]:
    info = ""
    if os.path.isfile(p):
        try:
            info = " hooks=" + str(bool(json.load(open(p)).get("hooks")))
        except Exception as e:  # noqa
            info = f" unreadable {e!r}"
    print(f"exists={os.path.exists(p)!s:5s} {p}{info}")

# python + sqlite used by the hooks
py = "/usr/bin/python3"
out = subprocess.run([py, "-c", "import sys, sqlite3; print(sys.version.split()[0], sqlite3.sqlite_version)"],
                     capture_output=True, text=True).stdout.split()
print(f"{py}: python {out[0]}, sqlite {out[1]} (contentless_delete needs >= 3.43)")
print(f"this interpreter: {sys.executable} python {sys.version.split()[0]} sqlite {sqlite3.sqlite_version}")
src = open(os.path.join(os.environ['HOME'], '.claude/hooks/umem/umem.py')).read()
for v in (6, 7, 8, 9):
    try:
        ast.parse(src, feature_version=(3, v))
        print(f"umem.py parses with feature_version 3.{v}: yes")
    except SyntaxError as e:
        print(f"umem.py parses with feature_version 3.{v}: NO ({e})")
c = sqlite3.connect(":memory:")
try:
    c.execute("CREATE VIRTUAL TABLE f USING fts5(text, content='', contentless_delete=1)")
    c.execute("INSERT INTO f(rowid, text) VALUES (1, 'x')")
    c.execute("DELETE FROM f WHERE rowid=1")
    print("FTS5 contentless_delete: works")
except sqlite3.Error as e:
    print(f"FTS5 contentless_delete: FAILS {e}")
