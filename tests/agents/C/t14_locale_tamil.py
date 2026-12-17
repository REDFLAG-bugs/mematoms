"""Tamil / Hindi text through summarise() (stdin to claude -p uses the locale encoding) under the current locale.
Run twice: normally, and with LC_ALL=C LANG=C in front of the harness command (hooks may start with a bare env)."""
import sys, os, locale; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
os.environ["CLAUDE_STUB"] = "ok"
fresh(); open(os.path.join(BASE, "hook.log"), "w").close()
print("LC_ALL =", os.environ.get("LC_ALL"), "| preferred encoding:", locale.getpreferredencoding(False))
body, method = umem.summarise("[2026-10-29T10:00] USER: ஆபீஸ்ல meeting இருக்கு, नमस्ते — WER 0.379", lid(), "loc00001")
print("method:", method, "| hook.log:", hooklog().strip()[20:160])
