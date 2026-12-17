"""B-t04: looks_long() false positives (short everyday prompts flagged) and misses (real long tasks not flagged)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bcommon import *

fp = [  # ordinary, quick prompts -> should be False
    "Did all the tests pass? Show me the full error for each failing one.",
    "Is the train loss going down? Check the full log on gpu-host quickly.",
    "What is the complete path of the checkpoint we used in the last run?",
    "Can you review the commit message once and fix the typo in it please?",
    "ok, go ahead with all of them, each one is fine, thanks a lot for this",
    "What does 'end-to-end' mean in the paper title? Just a one-line answer.",
    "Print the whole WER table again, the full one from the last eval, please",
]
miss = [  # real long tasks -> should be True
    "Run the LID eval on the new checkpoint and write up the results in the docs for the team",
    "Set up streaming inference for the cache-aware model on GPU 0 and report RTF and WER",
    "Move the data loader to webdataset shards and re-run training from the last checkpoint",
    "Fix every bug you find in the decoding pipeline",  # 1 keyword, short
    "Re-train the model with the cleaned Vaani labels and compare against v4 on all test sets",  # 'Re-train' + 'all' ?
    "புதிய checkpoint-ஐ வைத்து எல்லா test set-லும் eval ஓட்டி, WER அட்டவணையை docs-ல் எழுது",
    "नए checkpoint पर सारे test sets का eval चलाओ और नतीजे docs में लिखो, फिर commit करो",
]
print("False positives (flagged as long, but quick):")
for t in fp:
    print(f"  looks_long={umem.looks_long(t)!s:5} kw={umem.LONG.findall(t)}  len={len(t)}  {t!r}")
print("Misses (real long tasks, not flagged):")
for t in miss:
    print(f"  looks_long={umem.looks_long(t)!s:5} kw={umem.LONG.findall(t)}  len={len(t)}  {t!r}")
print(f"FP rate on sample: {sum(map(umem.looks_long, fp))}/{len(fp)};  miss rate: {sum(not umem.looks_long(t) for t in miss)}/{len(miss)}")
print("Repeated word counts twice:", umem.LONG.findall("all good, all done, thanks a lot for everything here today, see you!!"),
      umem.looks_long("all good, all done, thanks a lot for everything here today, see you!!"))
