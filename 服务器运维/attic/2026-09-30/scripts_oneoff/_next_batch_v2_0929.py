"""Merge all pending paper pools into one deduplicated next-batch list.

Sources: next_batch.json, batch400.json, batch_retry.json
Excludes: papers already in the DB (by arxiv_id).
Output:   next_batch_v2_0929.json  (ready to feed the extraction pipeline)
Also prints a breakdown by journal / year / source.
"""

import collections
import json
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
OUT = os.path.join(BASE, "next_batch_v2_0929.json")
SRC_FILES = ["next_batch.json", "batch400.json", "batch_retry.json"]

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
have = {r[0] for r in con.execute("SELECT arxiv_id FROM papers")}
print("papers already in DB:", len(have))

seen, merged = set(), []
per_src = {}
for name in SRC_FILES:
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        continue
    try:
        b = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        print(name, "load fail", e)
        continue
    if not isinstance(b, list):
        continue
    kept = 0
    for x in b:
        aid = x.get("arxiv_id")
        if not aid or aid in have or aid in seen:
            continue
        seen.add(aid)
        x = dict(x)
        x["source_file"] = name
        merged.append(x)
        kept += 1
    per_src[name] = (len(b), kept)

print("\nsource breakdown (total, new):")
for k, v in per_src.items():
    print(f"  {k}: {v[0]} -> new {v[1]}")

jl = collections.Counter(x.get("journal") for x in merged)
print("\nby journal:", dict(jl))
yr = [x.get("year") or x.get("pub_year") for x in merged]
yc = collections.Counter(yr)
print("by year:", sorted(yc.items()))

# order: journal (annals, inventiones, jams, acta, ihes) then year asc
ORDER = {"annals": 0, "inventiones": 1, "jams": 2, "acta": 3, "ihes": 4}
merged.sort(key=lambda x: (ORDER.get(x.get("journal"), 9),
                           x.get("year") or x.get("pub_year") or 0,
                           x.get("arxiv_id", "")))

json.dump(merged, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"\nwrote {OUT}: {len(merged)} papers")
print("sample:", json.dumps(merged[0], ensure_ascii=False)[:300])
