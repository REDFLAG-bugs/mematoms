import json, re, collections
from _common import *
tags = collections.Counter(); listtext = []; flags = collections.Counter(); kept_tags = collections.Counter()
for raw in open(FIX, encoding="utf-8"):
    r = json.loads(raw); m = r.get("message") or {}
    if r.get("type") == "user":
        c = m.get("content")
        for k in ("isMeta", "isCompactSummary", "isSidechain", "isVisibleInTranscriptOnly"):
            if r.get(k): flags[k] += 1
        if isinstance(c, str):
            tags.update(re.findall(r"<([a-z][a-z0-9-]*)>", c))
        elif isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "text":
                    listtext.append(b["text"][:100])
                flags["block:" + str(b.get("type"))] += 1
for ts, role, t in umem.messages(FIX):
    kept_tags.update(re.findall(r"<([a-z][a-z0-9-]*)>", t))
print("tags in user string content:", tags.most_common())
print("tags surviving into archive:", kept_tags.most_common())
print("flags/blocks:", flags)
print("user text blocks inside list content (dropped by archive):", len(listtext))
for t in listtext[:8]: print("   ", repr(t))
