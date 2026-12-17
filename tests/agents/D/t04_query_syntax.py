"""CLI search with awkward queries: does it crash with a traceback? Do Indic words / office-ல match?"""
from _common import *
fresh_db()
P = proj()
umem.archive(FIX, "fixture", P, LID)
tr = write_jsonl(os.path.join(WORK, "indic.jsonl"), [
    user("நாளைக்கு office-ல meeting இருக்கு, don't forget"),
    asst("ମୁଁ ଭଲ ଅଛି। Odia line for the test"),
    user("हिंदी में बात करो please, C++ and 3:30 pm"),
    asst("Tamil word தமிழ் and Hindi जीवन again")])
umem.archive(tr, "indicses", P, LID)
cases = ["Odia", "जीवन", "हिंदी", "தமிழ்", "ମୁଁ", "office-ல", '"office-ல"', "office ல", "don't", '"don\'t"', "NOT", "NOT Odia",
         "Odia NOT", '"unbalanced', "C++", "3:30", "text:Odia", "foo:bar", "*", "Odia*", "-Odia", "(Odia", "a AND", "NEAR", "ல", "OR", ""]
crash = []
for q in cases:
    rc, out, err = cli("search", q)
    first = out.strip().splitlines()[0][:90] if out.strip() else ""
    last = err.strip().splitlines()[-1] if err.strip() else ""
    print(f"{q!r:16} rc={rc} {'TRACEBACK ' + last if 'Traceback' in err else first}")
    if "Traceback" in err:
        crash.append(q)
check("no query crashes the CLI with a traceback", not crash, f"{len(crash)}/{len(cases)} crash: {crash}")
rc, out, err = cli("search", '"office-ல"')
check("quoted phrase \"office-ல\" finds the Tamil message", "indicses" in out, out.strip()[:120])
done()
