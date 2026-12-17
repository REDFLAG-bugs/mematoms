"""Search result quality: Indic tokenisation, role filter applied after LIMIT, snippet position, -n edge values."""
from _common import *
fresh_db()
P = proj()
recs = [user("தமிழ் பேசு. हिंदी में. ମୁଁ ଭଲ"), ]
# 40 assistant messages that mention 'checkpoint' many times (rank high), then ONE user message that mentions it once
for i in range(40):
    recs.append(asst("checkpoint checkpoint checkpoint step %d" % i))
recs.append(user("long user prompt " + "filler words here " * 50 + " where is the checkpoint saved?"))
umem.archive(write_jsonl(os.path.join(WORK, "rank.jsonl"), recs), "ranksess", P, LID)
c = sqlite3.connect(DB)
c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.v USING fts5vocab(main, 'fts', 'row')")
toks = [r[0] for r in c.execute("SELECT term FROM temp.v") if any(ord(ch) > 0x900 for ch in r[0])]
print("Indic index terms:", toks)
check("Indic words are indexed as whole words (not split at vowel signs)", set(["தமிழ்", "हिंदी", "ମୁଁ"]) <= set(toks))
rc, out, err = cli("search", "தமி")
check("a partial Tamil fragment does not match a whole word", "no matches" in out, out.strip()[:80])

# false positive: two unrelated Hindi words reduce to the same index tokens as 'हिंदी' (ह + द)
umem.archive(write_jsonl(os.path.join(WORK, "fp.jsonl"), [user("हाँ दो बजे मिलते हैं")]), "falsepos", P, LID)
rc, out, err = cli("search", "हिंदी")
print("search 'हिंदी' ->", [l[:60] for l in out.splitlines() if l.startswith("[")])
check("searching 'हिंदी' does not return 'हाँ दो बजे' (no Hindi word हिंदी in it)", "falsepos" not in out)
m = sqlite3.connect(":memory:")
m.execute("CREATE VIRTUAL TABLE f USING fts5(text, content='', contentless_delete=1, tokenize=\"unicode61 remove_diacritics 0 categories 'L* N* Co M*'\")")
m.execute("INSERT INTO f(rowid, text) VALUES (1, 'हाँ दो बजे मिलते हैं'), (2, 'हिंदी में बात'), (3, 'தமிழ் பேசு')")
print("with categories 'L* N* Co M*': हिंदी ->", [r[0] for r in m.execute("SELECT rowid FROM f WHERE f MATCH 'हिंदी'")],
      " தமி ->", [r[0] for r in m.execute("SELECT rowid FROM f WHERE f MATCH 'தமி'")],
      " தமி* ->", [r[0] for r in m.execute("SELECT rowid FROM f WHERE f MATCH 'தமி*'")])

rc, out, err = cli("search", "checkpoint", "-r", "user", "-n", "1")
print("search checkpoint -r user -n 1 ->", out.strip()[:100])
check("role filter finds the user message that exists", "user:" in out, "role is filtered after LIMIT n*3, so 'no matches'")

rc, out, err = cli("search", "checkpoint", "-n", "1")
check("-n 1 prints one hit", out.count("\n[") + out.startswith("[") == 1)
rc, out, err = cli("search", "checkpoint", "-n", "0")
print("-n 0 ->", repr(out[:80]))
rc, out, err = cli("search", "checkpoint", "-n", "-1")
print("-n -1 ->", out.count("ranksess"), "hits printed")

rc, out, err = cli("search", "saved")
print("snippet for 'saved':", out.strip()[:160])
check("snippet contains the matched word", "saved" in out)
done()
