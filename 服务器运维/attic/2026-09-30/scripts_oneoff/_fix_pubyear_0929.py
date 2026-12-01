"""Fix: run_pilot.py crashes with KeyError 'pub_year' on next_batch.json entries.

next_batch.json stores the year under "year" (candidates.json uses "pub_year").
Line 599 already reads it safely via .get(); the INSERT into problems (line ~621)
still uses cand["pub_year"] and blows up -> 13 papers stuck at fetch_status=crashed.

Also normalises next_batch_v2_0929.json so every entry carries pub_year.

Backup: run_pilot.py.bak_0929
"""

import json
import os
import py_compile
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "run_pilot.py")
BAK = os.path.join(BASE, "run_pilot.py.bak_0929")
BATCH = os.path.join(BASE, "next_batch_v2_0929.json")

OLD = '(pid, cand["arxiv_id"], cand["journal"], cand["pub_year"], quote,'
NEW = (' (pid, cand["arxiv_id"], cand["journal"],'
       ' cand.get("pub_year") or cand.get("year") or 0, quote,')

txt = open(SRC, encoding="utf-8").read()
n = txt.count(OLD)
print(f"occurrences of the buggy line: {n}")
if n != 1:
    print("ABORT: expected exactly 1")
    raise SystemExit(1)

if not os.path.exists(BAK):
    shutil.copy2(SRC, BAK)
    print("backup ->", BAK)

txt = txt.replace(OLD, NEW)
open(SRC, "w", encoding="utf-8").write(txt)
py_compile.compile(SRC, doraise=True)
print("patched + syntax check OK")

# normalise the batch file
b = json.load(open(BATCH, encoding="utf-8"))
fixed = 0
for x in b:
    if not x.get("pub_year"):
        y = x.get("year") or x.get("pub_year")
        if y:
            x["pub_year"] = int(y)
            fixed += 1
json.dump(b, open(BATCH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"next_batch_v2_0929.json: added pub_year to {fixed}/{len(b)} entries")
