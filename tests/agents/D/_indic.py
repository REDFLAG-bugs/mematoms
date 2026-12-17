import re, collections
from _common import *
c = collections.Counter()
for ts, role, t in umem.messages(FIX):
    for w in re.findall(r"[ऀ-෿][ऀ-෿‌‍]*", t):
        c[(w, "deva" if w[0] < "ঀ" else "odia" if "଀" <= w[0] < "஀" else "tamil" if "஀" <= w[0] < "ఀ" else "other")] += 1
for script in ("deva", "odia", "tamil"):
    print(script, [w for (w, s), n in c.most_common() if s == script][:8])
print([t[:200] for _, _, t in umem.messages(FIX) if "ல" in t][:3])
