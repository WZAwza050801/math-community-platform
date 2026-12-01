#!/usr/bin/env python3
"""List papers the pipeline still needs the LaTeX source for.

Run on node01. Prints + writes cache_gap.json: every candidate whose fetch_status
is not done AND which has no usable entry in latex_cache. Those are exactly the
papers that will stall a lane on an arXiv download timeout.

Usage: python3 _cache_gap_v2.py [candidates.json] [min_bytes]
"""
import json, os, sqlite3, sys

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)
CAND = sys.argv[1] if len(sys.argv) > 1 else "next_batch_v2_0929.json"
MINB = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
CACHE = "latex_cache"


def safe(aid):
    return aid.replace("/", "_")


def has(aid):
    s = safe(aid)
    for ext in (".tex", ".ar5iv.txt"):
        p = os.path.join(CACHE, s + ext)
        if os.path.exists(p) and os.path.getsize(p) >= MINB:
            return True
    return False


cands = json.load(open(CAND, encoding="utf-8"))
con = sqlite3.connect("file:db.sqlite3?mode=ro", uri=True)
st = {r[0]: r[1] for r in con.execute("SELECT arxiv_id, fetch_status FROM papers")}

todo, gap = [], []
for c in cands:
    aid = c["arxiv_id"]
    s = st.get(aid, "NOT_IN_DB")
    if s in ("extracted", "no_fulltext"):
        continue
    todo.append(aid)
    if not has(aid):
        gap.append(aid)

print(f"candidates        : {len(cands)}")
print(f"still to process  : {len(todo)}")
print(f"WITHOUT CACHE     : {len(gap)}   <- these stall lanes on download")
json.dump(gap, open("cache_gap.json", "w", encoding="utf-8"), ensure_ascii=False)
print("wrote cache_gap.json")
print("sample:", gap[:8])
