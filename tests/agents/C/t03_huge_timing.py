"""Time every step of handoff() on the real 7 MB transcript and on a 50 MB synthetic one (all conversation text,
the worst case), with stub claude ok. Budget: PreCompact hook timeout 600 s, of which claude -p may use 480 s."""
import sys, os, glob, time, lzma, random, resource; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ["CLAUDE_STUB"] = "ok"

syn = tmp("synthetic_50MB.jsonl")
if not os.path.exists(syn) or os.path.getsize(syn) < 50e6:
    random.seed(1)
    words = ("WER CER model train eval GPU loss step checkpoint tamil english codeswitch decode beam lm fusion "
             "0.379 0.412 /home/gpu-host/ckpt nemo asr-model fastconformer streaming chunk latency 40ms").split()
    with open(syn, "w") as fh:
        i = 0
        while fh.tell() < 50_000_000:
            txt = " ".join(random.choice(words) for _ in range(400))
            r = user(txt, f"2026-10-29T{i // 3600 % 24:02d}:{i // 60 % 60:02d}:{i % 60:02d}") if i % 2 == 0 else asst(txt)
            fh.write(json.dumps(r) + "\n"); i += 1

for tp in (REAL, syn):
    fresh()
    print(f"=== {os.path.basename(tp)}: {os.path.getsize(tp) / 1e6:.1f} MB")
    t0 = time.time(); text = umem.conversation(tp); t1 = time.time()
    print(f"conversation(): {t1 - t0:6.2f} s  -> {len(text) / 1e6:.2f} M chars")
    t0 = time.time()
    with lzma.open(tmp("raw_probe.xz"), "wt", encoding="utf-8", preset=9) as fh: fh.write(text)
    t1 = time.time(); print(f"raw .txt.xz preset 9: {t1 - t0:6.2f} s  -> {os.path.getsize(tmp('raw_probe.xz')) / 1e6:.2f} MB")
    t0 = time.time(); r = umem.archive(tp, "huge0001", lid()); t1 = time.time()
    print(f"archive() (parse again + PRESET_EXTREME + FTS): {t1 - t0:6.2f} s  -> {r}")
    t0 = time.time(); path, opened = umem.handoff({"session_id": "huge0001", "transcript_path": tp, "cwd": os.path.join(HOME, "LID")}, lid(), "timing")
    t1 = time.time()
    print(f"whole handoff() with stub claude (instant): {t1 - t0:6.2f} s; handoff {os.path.getsize(path)} bytes")
    print(f"=> time left for claude -p inside the 600 s hook: {600 - (t1 - t0):.0f} s (summarise allows 480 s)")
print(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.0f} MB")
