"""What exactly is stored? One transcript with every common record shape; check which texts land in the archive,
whether a pasted secret is readable from the compressed blob and from the FTS index, and the file mode of the DB."""
import lzma
from _common import *
fresh_db()
P = proj()
SECRET = "sk-ant-api03-FAKEKEY1234567890abcdef"
recs = [
  ("user prompt with pasted secret", user(f"use this key {SECRET} for the run")),
  ("system-reminder inside prompt", user("<system-reminder>REMINDER_TEXT</system-reminder>real prompt text")),
  ("task-notification", user("<task-notification><summary>TASKNOTE_TEXT</summary></task-notification>")),
  ("slash command", user("<command-name>/clear</command-name><command-args>CMDARGS_TEXT</command-args>")),
  ("! shell command + output", user("<bash-input>cat .env</bash-input><bash-stdout>DB_PASSWORD=BASHOUT_SECRET</bash-stdout>")),
  ("hook output / caveat (isMeta)", dict(user("<local-command-caveat>CAVEAT_TEXT</local-command-caveat>"), isMeta=True)),
  ("compact summary (isCompactSummary)", dict(user("This session is being continued... COMPACTSUM_TEXT"), isCompactSummary=True)),
  ("prompt with an image (list content)", {"type": "user", "timestamp": "2026-10-29T10:00:00Z", "cwd": LID, "message": {"content": [
      {"type": "text", "text": "IMAGEPROMPT_TEXT what is in this screenshot?"}, {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]}}),
  ("tool result", {"type": "user", "timestamp": "2026-10-29T10:00:00Z", "cwd": LID, "message": {"content": [
      {"type": "tool_result", "content": "TOOLRESULT_TEXT"}]}}),
  ("assistant tool_use input", {"type": "assistant", "timestamp": "2026-10-29T10:00:00Z", "cwd": LID, "message": {"content": [
      {"type": "tool_use", "name": "Bash", "input": {"command": "TOOLINPUT_TEXT"}}]}}),
  ("assistant thinking", {"type": "assistant", "timestamp": "2026-10-29T10:00:00Z", "cwd": LID, "message": {"content": [
      {"type": "thinking", "thinking": "THINKING_TEXT"}]}}),
  ("assistant text", asst("ASSISTANT_TEXT reply")),
  ("subagent (sidechain) prompt", dict(user("SIDECHAIN_TEXT subagent brief"), isSidechain=True)),
]
tr = write_jsonl(os.path.join(WORK, "privacy.jsonl"), [r for _, r in recs])
umem.archive(tr, "privacy", P, LID)
c = sqlite3.connect(DB)
blob = lzma.decompress(c.execute("SELECT z FROM convo").fetchone()[0]).decode()
c.execute("CREATE VIRTUAL TABLE temp.v USING fts5vocab(main, 'fts', 'row')")
vocab = {r[0] for r in c.execute("SELECT term FROM temp.v")}
marks = ["FAKEKEY1234567890abcdef", "REMINDER_TEXT", "TASKNOTE_TEXT", "CMDARGS_TEXT", "BASHOUT_SECRET", "CAVEAT_TEXT", "COMPACTSUM_TEXT",
         "IMAGEPROMPT_TEXT", "TOOLRESULT_TEXT", "TOOLINPUT_TEXT", "THINKING_TEXT", "ASSISTANT_TEXT", "SIDECHAIN_TEXT"]
print(f"{'record shape':38} {'stored in blob':15} in FTS vocabulary")
for (label, _), m in zip(recs, marks):
    print(f"{label:38} {str(m in blob):15} {m.lower().split('_')[0] in vocab or m.lower() in vocab}")
raw = open(DB, "rb").read()
print("secret visible with `strings` on the DB file:", SECRET.encode() in raw, "| secret tokens in FTS vocab:",
      [t for t in vocab if t.startswith(("sk", "fakekey"))])
rc, out, err = cli("search", "FAKEKEY1234567890abcdef"); print("search for the key ->", out.strip()[:110])
mode = oct(os.stat(DB).st_mode & 0o777); dmode = oct(os.stat(umem.BASE).st_mode & 0o777)
print("DB file mode", mode, "store dir mode", dmode)
check("a pasted secret is not kept in clear text in the archive", SECRET not in blob, "stored (LZMA is compression, not encryption)")
check("`! shell` output (<bash-stdout>) is not archived", "BASHOUT_SECRET" not in blob)
check("prompts sent with an image are archived", "IMAGEPROMPT_TEXT" in blob, "list-form user content is dropped")
check("DB file is private to the user (0600)", mode == "0o600", mode)
done()
