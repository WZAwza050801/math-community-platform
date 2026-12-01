#!/usr/bin/env python3
"""Replicate run_pilot.main()'s todo/cache logic EXACTLY and name the papers
it considers cache-missing. Anything listed here will stall a lane on an arXiv
download that node01 cannot complete.
"""
import json, os, sqlite3

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)
LATEX_CACHE = os.path.join(BASE, "latex_cache")

cands = json.loads(open("next_batch_v2_0929.json", encoding="utf-8").read())
conn = sqlite3.connect("db.sqlite3")
# verbatim run_pilot.done_ids
done = {r[0] for r in conn.execute(
    "SELECT arxiv_id FROM papers WHERE fetch_status='extracted'")}
todo = [c for c in cands if c["arxiv_id"] not in done]


def has(c):
    stem = c["arxiv_id"].replace("/", "_")
    return (os.path.exists(os.path.join(LATEX_CACHE, f"{stem}.tex"))
            or os.path.exists(os.path.join(LATEX_CACHE, f"{stem}.ar5iv.txt")))


miss = [c for c in todo if not has(c)]
print(f"candidates={len(cands)}  done(extracted)={len(done)}  todo={len(todo)}")
print(f"CACHE-MISSING: {len(miss)}")
for c in miss:
    stem = c["arxiv_id"].replace("/", "_")
    f1 = os.path.join(LATEX_CACHE, stem + ".tex")
    f2 = os.path.join(LATEX_CACHE, stem + ".ar5iv.txt")
    s1 = os.path.getsize(f1) if os.path.exists(f1) else None
    s2 = os.path.getsize(f2) if os.path.exists(f2) else None
    st = conn.execute("SELECT fetch_status FROM papers WHERE arxiv_id=?",
                      (c["arxiv_id"],)).fetchone()
    print(f"  {c['arxiv_id']:<16} {c.get('journal',''):<12} status={st[0] if st else 'NOT_IN_DB':<15}"
          f" .tex={s1} .ar5iv={s2}")

# also: which todo entries are already terminal (no_fulltext) and should never retry
term = [c for c in todo if (conn.execute(
    "SELECT fetch_status FROM papers WHERE arxiv_id=?", (c["arxiv_id"],)).fetchone() or ("",))[0]
        in ("no_fulltext",)]
print(f"\nterminal-but-still-in-todo (no_fulltext): {len(term)}")
for c in term[:10]:
    print("   ", c["arxiv_id"], c.get("journal", ""))
json.dump([c["arxiv_id"] for c in miss],
          open("cache_missing_who.json", "w", encoding="utf-8"), ensure_ascii=False)
print("\nwrote cache_missing_who.json")
