import sqlite3, time, json, collections, re
from _common import *
print("sqlite", sqlite3.sqlite_version)
fresh_db()
t = time.time(); msgs = umem.messages(FIX); print("parse s", round(time.time()-t,2), "msgs", len(msgs))
t = time.time(); r = umem.archive(FIX, "fixture", proj(), LID); print("archive", r, "s", round(time.time()-t,2))
print("db bytes", os.path.getsize(DB), oct(os.stat(DB).st_mode))
c = sqlite3.connect(DB)
for t in ("convo","idx","fts_data","fts_idx","fts_docsize"):
    pass
print(c.execute("select name, sum(pgsize) from dbstat group by name order by 2 desc").fetchall())
