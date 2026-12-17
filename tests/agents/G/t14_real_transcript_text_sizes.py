"""G14: how much conversation text (what archive() re-compresses on every prompt) the user's REAL transcripts hold.
Read-only; uses umem.messages() from the sandbox copy. Estimate prompt-hook cost at ~0.43 s per MB of text (t3b/t3c)."""
import glob, json, os
import umem

rows = []
for t in glob.glob("/Users/example/.claude/projects/*/*.jsonl"):
    try:
        msgs = umem.messages(t)
    except Exception as e:  # noqa
        continue
    rows.append((os.path.getsize(t), len(json.dumps(msgs, ensure_ascii=False).encode()), len(msgs), t))
rows.sort(reverse=True)
print(f"{len(rows)} transcripts; largest 5 by file size:")
for size, text, n, t in rows[:5]:
    print(f"  file {size / 1e6:6.1f} MB  text {text / 1e6:5.2f} MB  {n:5d} msgs  est. archive {0.1 + text / 1e6 * 0.43:4.1f} s  {os.path.basename(t)[:8]}")
print(f"largest text: {max(r[1] for r in rows) / 1e6:.2f} MB")
