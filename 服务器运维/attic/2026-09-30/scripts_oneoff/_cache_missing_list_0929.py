"""List which papers of the 541-batch still need a LaTeX source download."""
import json
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "latex_cache")
OUT = os.path.join(BASE, "cache_missing_0929.json")
DB = os.path.join(BASE, "db.sqlite3")

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
done = {r[0] for r in con.execute(
    "SELECT arxiv_id FROM papers WHERE fetch_status='extracted'")}

batch = json.load(open(os.path.join(BASE, "next_batch_v2_0929.json"),
                       encoding="utf-8"))


def has_cache(aid):
    stem = aid.replace("/", "_")
    p = os.path.join(CACHE, stem + ".tex")
    return os.path.exists(p) and os.path.getsize(p) > 1500


need, cached, already = [], 0, 0
for x in batch:
    aid = x["arxiv_id"]
    if aid in done:
        already += 1
        continue
    if has_cache(aid):
        cached += 1
    else:
        need.append(aid)

print(f"batch={len(batch)} already_extracted={already} cached={cached} "
      f"need_download={len(need)}")
json.dump(need, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
print("wrote", OUT)
print("first 5:", need[:5])
