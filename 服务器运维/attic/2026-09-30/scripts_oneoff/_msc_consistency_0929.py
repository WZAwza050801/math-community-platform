"""Cross-check: card MSC primary vs the paper's own arXiv subject category.

arXiv categories are author-declared and coarse, while MSC is assigned per card
by the extractor. A mismatch is NOT necessarily an error (papers are often
interdisciplinary) but it is a cheap, high-signal triage list for human review.

Writes: msc_mismatch_0929.csv  (read-only w.r.t. the DB)
"""

import collections
import csv
import json
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
OUT = os.path.join(BASE, "msc_mismatch_0929.csv")

# arXiv category -> acceptable MSC 2-digit prefixes (MSC2020 top level)
MAP = {
    "math.AG": {"14", "11", "32", "13", "53"},
    "math.AT": {"55", "57", "18"},
    "math.AP": {"35", "34", "76", "37", "49"},
    "math.CA": {"26", "28", "30", "31", "32", "33", "40", "41", "42", "43", "44", "30"},
    "math.CO": {"05", "06", "52", "68"},
    "math.CT": {"18"},
    "math.CV": {"30", "32", "31"},
    "math.DG": {"53", "58", "51", "32"},
    "math.DS": {"37", "34", "28", "54"},
    "math.FA": {"46", "47", "28", "43"},
    "math.GM": {"00", "97"},
    "math.GN": {"00", "26", "28"},
    "math.GR": {"20", "22", "17"},
    "math.GT": {"57", "55", "51"},
    "math.HO": {"01", "34", "35"},
    "math.IT": {"94", "68", "62"},
    "math.KT": {"19", "55", "18"},
    "math.LO": {"03", "68", "06"},
    "math.MG": {"51", "53", "28", "49"},
    "math.MP": {"81", "82", "83", "35", "58"},
    "math.NA": {"65", "68", "41"},
    "math.NT": {"11", "14", "37", "05"},
    "math.OA": {"46", "47", "22"},
    "math.OC": {"49", "90", "65", "93"},
    "math.PR": {"60", "62", "28", "37"},
    "math.QA": {"17", "81", "16", "20"},
    "math.RA": {"13", "16", "17", "18"},
    "math.RT": {"20", "22", "17", "14"},
    "math.SG": {"53", "37", "58"},
    "math.SP": {"47", "58", "35", "81"},
    "math.ST": {"62", "60", "68"},
}

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

rows = con.execute(
    "SELECT pr.id, pr.arxiv_id, pr.label, pr.msc_primary, pr.self_contained,"
    "       e.primary_category, e.categories_json "
    "FROM problems pr LEFT JOIN paper_extra e ON e.arxiv_id = pr.arxiv_id"
).fetchall()
print("cards:", len(rows))

nocat = r0 = 0
bad = []
cat_dist = collections.Counter()
for cid, aid, label, msc, sc, pcat, cats in rows:
    if not pcat:
        nocat += 1
        continue
    cat_dist[pcat] += 1
    allow = MAP.get(pcat)
    if allow is None:
        continue
    m2 = (msc or "")[:2]
    if not m2.isdigit():
        r0 += 1
        continue
    if m2 not in allow:
        bad.append((cid, aid, label, msc, pcat,
                    (sc or "")[:110].replace("\n", " ")))

print("cards without arXiv category:", nocat)
print("cards with non-numeric msc_primary:", r0)
print("\narXiv category distribution (top 15):")
for k, v in cat_dist.most_common(15):
    print(f"  {k}: {v}")
print(f"\nmismatches: {len(bad)} / {sum(cat_dist.values())} "
      f"({len(bad)/max(1,sum(cat_dist.values()))*100:.1f}%)")

by_cat = collections.Counter(b[4] for b in bad)
print("\nmismatch by arXiv category (top 12):")
for k, v in by_cat.most_common(12):
    print(f"  {k}: {v} / {cat_dist[k]}")

with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["card_id", "arxiv_id", "label", "msc_primary",
                "arxiv_category", "statement_preview"])
    w.writerows(bad)
print(f"\nwrote {OUT}: {len(bad)} rows")
