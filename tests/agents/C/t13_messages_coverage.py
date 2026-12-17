"""messages(): which real user/assistant text is dropped from the handoff input?
(user prompts whose content is a list of blocks — e.g. a prompt with a pasted image — and texts starting '<command-')."""
import sys, os, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
lst = []
for raw in open(REAL, encoding="utf-8"):
    r = json.loads(raw)
    m = r.get("message") or {}
    if r.get("type") == "user" and isinstance(m.get("content"), list):
        texts = [c.get("text", "") for c in m["content"] if isinstance(c, dict) and c.get("type") == "text"]
        kinds = sorted({c.get("type") for c in m["content"] if isinstance(c, dict)})
        if texts and "tool_result" not in kinds:
            lst.append((kinds, texts[0][:90]))
print(f"real transcript: {len(lst)} user messages with list content holding text (not tool results) — all dropped by messages():")
for k, t in lst[:8]: print("  ", k, repr(t))
t = write_transcript(tmp("img_prompt.jsonl"), [
    {"type": "user", "timestamp": "2026-10-29T10:00:00", "message": {"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0K"}},
        {"type": "text", "text": "This plot shows WER 0.41 on Tamil; fix the LM weight to 0.3"}]}},
    user("<command-name>/model</command-name> switched; but also: keep GPU 1 for training"),
    asst("OK, LM weight set to 0.3.")])
msgs = umem.messages(t)
print("synthetic: messages() returns", msgs)
check("image+text prompt kept", any("LM weight to 0.3" in m[2] for m in msgs))
