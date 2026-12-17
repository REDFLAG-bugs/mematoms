import sys, os, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
t = time.time(); m = umem.messages(REAL); t1 = time.time() - t
c = umem.conversation(REAL)
print("msgs", len(m), "conv chars", len(c), "parse s %.2f" % t1, "S", S)
print(lid())
