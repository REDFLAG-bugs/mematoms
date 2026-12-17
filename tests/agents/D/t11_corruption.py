"""DB deleted / overwritten with garbage / truncated / one compressed blob damaged: what each command and hook does,
and the rebuild path (delete + ingest-all)."""
from _common import *
P = proj()
pd = os.path.join(HOME, ".claude", "projects", umem.slug(LID)); os.makedirs(pd, exist_ok=True)
tp = os.path.join(pd, "fixture.jsonl"); shutil.copy(FIX, tp)
tr2 = write_jsonl(os.path.join(WORK, "second.jsonl"), [user("second session about Odia data")])
data = {"session_id": "fixture", "transcript_path": tp, "cwd": LID, "prompt": "continue", "reason": "exit"}

def setup():
    fresh_db(); umem.archive(tp, "fixture", P, LID); umem.archive(tr2, "second", P, LID)

def run_all(label):
    print(f"== {label}")
    for args in (("stats",), ("sessions",), ("search", "Odia"), ("show", "fixture", "0", "1")):
        rc, out, err = cli(*args)
        print(f"  {' '.join(args):22} rc={rc} " + (("TRACEBACK " + err.strip().splitlines()[-1][:90]) if "Traceback" in err else out.strip().splitlines()[0][:90] if out.strip() else "(no output)"))
    for ev in ("session-start", "prompt", "session-end"):
        n0 = len(hooklog_tail(10**6))
        rc, out, err, dt = hook(ev, data)
        new = hooklog_tail(10**6)[n0:]
        print(f"  hook {ev:13} rc={rc} {dt:4.1f}s stdout={len(out)} chars stderr={'Traceback' if 'Traceback' in err else 'clean'} log={[l[20:110] for l in new]}")

setup(); os.remove(DB); run_all("DB deleted")
setup(); open(DB, "r+b").write(b"garbage!" * 64); run_all("first 512 bytes overwritten")
rc, out, err = cli("stats"); garbage_tb = "Traceback" in err
setup(); sz = os.path.getsize(DB); open(DB, "r+b").truncate(sz // 2); run_all(f"truncated {sz} -> {sz//2} bytes")
setup()
c = sqlite3.connect(DB); z = c.execute("SELECT z FROM convo WHERE session_id='fixture'").fetchone()[0]
c.execute("UPDATE convo SET z=? WHERE session_id='fixture'", (z[:len(z)//2],)); c.commit(); c.close()
print("== one compressed blob cut in half (session 'fixture'); 'second' is intact")
rc, out, err = cli("search", "Odia")
print("  search Odia rc", rc, err.strip().splitlines()[-1:] if err.strip() else out[:80])
check("a damaged blob in one session does not stop search from showing other sessions", rc == 0 and "second" in out)
check("CLI on a garbage DB prints a short error with the recovery step, not a traceback", not garbage_tb)

print("== recovery: rm conversations.db && umem.py ingest-all")
open(DB, "wb").write(b"junk" * 100)
os.remove(DB); rc, out, err = cli("ingest-all"); print("  ", out.strip().splitlines()[-1])
rc, out, err = cli("stats"); print("  ", out.strip()[:80])
rc, out, err = cli("search", "second session"); print("   search 'second session' after rebuild ->", out.strip()[:40])
check("rebuild restores sessions whose transcript is gone (only the archive had them)", "second" in out,
      "'second' had no transcript under ~/.claude/projects, so it is lost")
os.remove(tp)
done()
