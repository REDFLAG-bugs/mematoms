#!/usr/bin/env python3
"""Create the test fixtures the harness and the agent tests expect, with synthetic data only:
  python3 tests/make_fixture.py            -> tests/fixtures/projects.json, tests/fixtures/real_session.jsonl
real_session.jsonl imitates a long Claude Code transcript: ~230 user prompts, assistant replies, tool records, Hindi / Odia / Tamil text,
and a last usage record of ~600k tokens on a 1M-token model (the agents' tests used a private transcript of that shape)."""
import json, os, random, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures")
os.makedirs(FX, exist_ok=True)
shutil.copy(os.path.join(HERE, "..", "config", "projects.example.json"), os.path.join(FX, "projects.json"))
rng = random.Random(0)
words = "model data train benchmark tokenizer handoff session archive search window context हिंदी भाषा ଓଡ଼ିଆ தமிழ் office-ல WER 0.379".split()
rows, used = [], 20000
for i in range(232):
    ts = f"2026-10-28T{10 + i // 60:02d}:{i % 60:02d}:00Z"
    rows.append({"type": "user", "timestamp": ts, "cwd": "/tmp/project", "message": {"role": "user", "content": " ".join(rng.choices(words, k=12))}})
    rows.append({"type": "assistant", "timestamp": ts, "message": {"role": "assistant", "model": "claude-opus-5-5", "content": [
        {"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": "ls"}}]}})
    rows.append({"type": "user", "timestamp": ts, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": f"t{i}", "content": "x" * rng.randint(2000, 30000)}]}})
    used += 2580
    rows.append({"type": "assistant", "timestamp": ts, "message": {"role": "assistant", "model": "claude-opus-5-5", "content": [
        {"type": "text", "text": " ".join(rng.choices(words, k=60)) + "\n\nResult: WER 0.379, path /data/ckpt.pt."}],
        "usage": {"input_tokens": 10, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": used, "output_tokens": 300}}})
with open(os.path.join(FX, "real_session.jsonl"), "w", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"fixtures written to {FX} ({len(rows)} records, last usage {used + 1310} tokens)")
