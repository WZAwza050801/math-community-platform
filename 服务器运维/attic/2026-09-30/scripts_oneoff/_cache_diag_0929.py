#!/usr/bin/env python3
"""Why does run_pilot report cache-missing papers when the cache looks complete?

Reproduces run_pilot's _has_cache() verbatim and compares it against a
size-aware check, for the exact papers each lane is about to process.
"""
import json, os, sqlite3

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)
CACHE = os.path.join(BASE, "latex_cache")

cands = json.load(open("next_batch_v2_0929.json", encoding="utf-8"))
con = sqlite3.connect("file:db.sqlite3?mode=ro", uri=True)
st = {r[0]: r[1] for r in con.execute("SELECT arxiv_id, fetch_status FROM papers")}


def pilot_has(aid):
    """verbatim copy of run_pilot.main._has_cache"""
    stem = aid.replace("/", "_")
    return (os.path.exists(os.path.join(CACHE, f"{stem}.tex"))
            or os.path.exists(os.path.join(CACHE, f"{stem}.ar5iv.txt")))


def size_of(aid):
    stem = aid.replace("/", "_")
    best = 0
    for ext in (".tex", ".ar5iv.txt"):
        p = os.path.join(CACHE, stem + ext)
        if os.path.exists(p):
            best = max(best, os.path.getsize(p))
    return best


done = {r[0] for r in con.execute(
    "SELECT arxiv_id FROM papers WHERE fetch_status IN ('extracted','no_fulltext')")}
todo = [c["arxiv_id"] for c in cands if c["arxiv_id"] not in done]
print(f"candidates={len(cands)}  done={len(done)}  todo={len(todo)}")

miss = [a for a in todo if not pilot_has(a)]
print(f"\npilot-style cache-missing in todo: {len(miss)}")
for a in miss[:12]:
    print(f"   {a:<16} size={size_of(a)}")

# distribution over all todo
import collections
buckets = collections.Counter()
for a in todo:
    s = size_of(a)
    buckets["0 (absent)" if s == 0 else "<1.5KB" if s < 1500 else "<20KB" if s < 20000 else ">=20KB"] += 1
print("\n todo cache-size buckets:", dict(buckets))

# what about the ones seen timing out in the logs?
print("\nspot-check the timed-out IDs:")
for a in ["0710.3032", "math/0609096", "1401.3135"]:
    stem = a.replace("/", "_")
    p1 = os.path.join(CACHE, stem + ".tex")
    p2 = os.path.join(CACHE, stem + ".ar5iv.txt")
    print(f"  {a:<14} pilot_has={pilot_has(a)}  .tex={os.path.getsize(p1) if os.path.exists(p1) else '-'}"
          f"  .ar5iv={os.path.getsize(p2) if os.path.exists(p2) else '-'}"
          f"  in_todo={a in todo}  status={st.get(a,'NOT_IN_DB')}")

# cache dir overview
files = os.listdir(CACHE) if os.path.isdir(CACHE) else []
print(f"\ncache files={len(files)}")
small = sum(1 for f in files if os.path.getsize(os.path.join(CACHE, f)) < 1500)
print(f"  files <1.5KB: {small}")
