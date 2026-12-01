#!/usr/bin/env python3
"""How many remaining papers have ONLY the ar5iv cache (no .tex)?

Those are the ones fetch_fulltext() punishes: it tries export.arxiv.org and
arxiv.org/src FIRST (each ~110s timeout on this box, which has no arXiv route),
and only afterwards falls back to the ar5iv text it already has on disk.
"""
import json, os, sqlite3

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)
CACHE = os.path.join(BASE, "latex_cache")
cands = json.load(open("next_batch_v2_0929.json", encoding="utf-8"))
conn = sqlite3.connect("db.sqlite3")
done = {r[0] for r in conn.execute(
    "SELECT arxiv_id FROM papers WHERE fetch_status='extracted'")}
todo = [c["arxiv_id"] for c in cands if c["arxiv_id"] not in done]

tex_only = ar5iv_only = neither = both = 0
examples = []
for aid in todo:
    stem = aid.replace("/", "_")
    t = os.path.join(CACHE, stem + ".tex")
    h = os.path.join(CACHE, stem + ".ar5iv.txt")
    has_t = os.path.exists(t) and os.path.getsize(t) > 1500
    has_h = os.path.exists(h) and os.path.getsize(h) > 3000
    if has_t:
        tex_only += 1
        both += 1 if has_h else 0
    elif has_h:
        ar5iv_only += 1
        if len(examples) < 8:
            examples.append((aid, os.path.getsize(h)))
    else:
        neither += 1

print(f"remaining todo            : {len(todo)}")
print(f"  has .tex (fast path)    : {tex_only}")
print(f"  AR5IV-ONLY (220s penalty): {ar5iv_only}   <- wasted ~{ar5iv_only*220//60} min of lane time")
print(f"  no cache at all         : {neither}")
print()
print("ar5iv-only examples:")
for a, s in examples:
    print(f"   {a:<16} {s/1024:.0f} KB")
json.dump([a for a in todo
           if not (os.path.exists(os.path.join(CACHE, a.replace('/', '_') + '.tex')))
           and os.path.exists(os.path.join(CACHE, a.replace('/', '_') + '.ar5iv.txt'))],
          open("ar5iv_only.json", "w", encoding="utf-8"), ensure_ascii=False)
print("\nwrote ar5iv_only.json")
