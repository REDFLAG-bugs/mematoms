"""F-06: graph-building edge cases, in-process against throw-away DBs under agents/F/work/graphdb_*:
TF-IDF with 1 session, 2 sessions, identical sessions, no-text sessions; and the handoff arc to a replacement session that is live
but not archived yet (timestamp formats 'YYYY-MM-DD HH:MM:SS' vs 'YYYY-MM-DDTHH:MM:SS').
Run: python3 $S/harness.py py F $S/tests/F/t06_graph_logic.py"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _web import HOME
import umem, umem_web

ROOT = os.path.dirname(HOME)


def fresh(name):
    base = os.path.join(ROOT, "work", "graphdb_" + name)
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base)
    umem.BASE, umem.DB = base, os.path.join(base, "conversations.db")
    umem_web._cache.update(key=None, graph=None)
    return base


def add(base, sid, texts, root="/p/A", ts0="2026-10-20T10:00:00Z"):
    p = os.path.join(base, sid + ".jsonl")
    with open(p, "w") as fh:
        for t in texts:
            fh.write(json.dumps({"type": "user", "timestamp": ts0, "message": {"content": t}}) + "\n")
    umem.archive(p, sid, {"_root": root, "name": os.path.basename(root)}, root)


def summary(g):
    topic = [(l["source"], l["target"], l["weight"]) for l in g["links"] if l["kind"] == "topic"]
    return {n["id"]: n.get("top_terms") for n in g["nodes"]}, topic


A = "speech recognition tamil english codeswitch decoder beam conformer tokenizer vocabulary"
B = "speech recognition tamil english codeswitch decoder beam conformer tokenizer streaming latency"
C = "kitchen recipe garlic onion tomato curry rice lentils spices"

b = fresh("one")
add(b, "only", [A])
print("1 session:", summary(umem_web.build_graph()))

b = fresh("two_similar")
add(b, "s1", [A]); add(b, "s2", [B], ts0="2026-10-21T10:00:00Z")
print("2 near-identical sessions (10 of 11 words shared):", summary(umem_web.build_graph()))

b = fresh("two_identical")
add(b, "s1", [A]); add(b, "s2", [A], ts0="2026-10-21T10:00:00Z")
print("2 identical sessions:", summary(umem_web.build_graph()))

b = fresh("three")
add(b, "s1", [A]); add(b, "s2", [B], ts0="2026-10-21T10:00:00Z"); add(b, "s3", [C], ts0="2026-10-22T10:00:00Z")
print("same 2 + 1 unrelated session:", summary(umem_web.build_graph()))

b = fresh("notext")
add(b, "s1", [A]); add(b, "s2", ["the and of 123 456 ok yes"], ts0="2026-10-21T10:00:00Z"); add(b, "s3", [""], ts0="2026-10-22T10:00:00Z")
g = umem_web.build_graph()
print("stopword-only + empty-text sessions:", summary(g), "| nodes:", [n["id"] for n in g["nodes"]])

# handoff → replacement session that is live but not yet archived
b = fresh("handoff")
add(b, "old", [A], ts0="2026-10-29T09:00:00Z")
c = umem.db()
with c:
    c.execute("INSERT INTO handoffs VALUES ('/h/AUTO_HANDOFF.md','old','/p/A','2026-10-29 10:00:00','context full','')")
    c.execute("INSERT INTO live VALUES ('new-live','/p/A','A','/p/A',?, '2026-10-29 10:00:05','2026-10-29 10:01:00','continue', NULL)",
              (os.getpid(),))
c.close()
g = umem_web.build_graph()
print("handoff at 10:00:00, replacement session live since 10:00:05 (not archived yet):")
print("   node first values:", {n["id"]: n["first"] for n in g["nodes"]})
print("   links:", [(l["kind"], l["source"], l["target"]) for l in g["links"]])
add(b, "new-live", [B], ts0="2026-10-29T10:00:05Z")
umem_web._cache.update(key=None)
g = umem_web.build_graph()
print("   after the replacement session is archived:", [(l["kind"], l["source"], l["target"]) for l in g["links"]])
