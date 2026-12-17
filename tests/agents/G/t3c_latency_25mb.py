"""G3c (25 MB variant of t3b) G3b: the fixture is mostly tool output (only 108 text messages in 7 MB), so archive() is cheap. A long chat-heavy session
is different: archive() re-compresses ALL text with LZMA preset 9|EXTREME on every prompt. Build text-heavy transcripts
(2 / 5 / 10 MB of user+assistant text) and time the prompt hook (timeout 10 s) and session-end (timeout 15 s)."""
import json, os, random
from common import run, hook_input, WORK

random.seed(1)
words = open(__file__).read().split() + ["WER", "0.379", "Tamil", "Hindi", "codemix", "GPU", "train", "eval", "handoff", "decision"]


def build(path, mb):
    if os.path.exists(path):
        return
    with open(path, "w") as fh:
        size, i = 0, 0
        while size < mb * 1e6:
            role = "user" if i % 2 == 0 else "assistant"
            text = " ".join(random.choice(words) for _ in range(400))
            rec = ({"type": "user", "timestamp": "2026-10-28T12:00:00Z", "message": {"role": "user", "content": text}} if role == "user" else
                   {"type": "assistant", "timestamp": "2026-10-28T12:00:01Z", "message": {"role": "assistant", "model": "claude-opus-5-5",
                    "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 10, "output_tokens": 10}}})
            line = json.dumps(rec) + "\n"
            fh.write(line)
            size += len(line)
            i += 1


for mb in (25,):
    p = os.path.join(WORK, f"texty_{mb}mb.jsonl")
    build(p, mb)
    for ev, limit in (("prompt", 10), ("session-end", 15)):
        r = run(ev, hook_input("x", sid=f"g-texty-{mb}", transcript=p, prompt="hi there, what next?"),
                env={"UMEM_EARLY_HANDOFF": "0"}, timeout=limit)
        print(f"text-heavy {mb:3d} MB  {ev:12s} {r['ms']:8.0f} ms  timeout {limit} s  "
              f"{'KILLED AT TIMEOUT (as Claude Code would)' if r['timed_out'] else 'ok'}  stdout has context: {'additionalContext' in r['out']}")
