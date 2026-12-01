"""Card MSC vs paper arXiv category -- three-tier triage (v2).

Tier 1 CORE     : MSC 2-digit prefix is the canonical home of the arXiv category
Tier 2 EXTENDED : plausible cross-disciplinary (papers routinely straddle fields)
Tier 3 FAR      : MSC has no plausible link to the category -> human review list

Only Tier 3 is exported as a review shortlist. Tiers 1/2 are reported as a data
quality figure, never labelled "errors".
"""

import collections
import csv
import json
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
OUT = os.path.join(BASE, "msc_far_mismatch_0929.csv")

CORE = {
    "math.AG": {"14"}, "math.NT": {"11"}, "math.DS": {"37"},
    "math.DG": {"53", "58"}, "math.PR": {"60"}, "math.GR": {"20"},
    "math.AP": {"35", "34"}, "math.RT": {"20", "22", "17"},
    "math.GT": {"57"}, "math.SG": {"53", "37"}, "math.CV": {"30", "32"},
    "math.MG": {"51", "52", "28"}, "math.CA": {"26", "28", "30", "31", "32",
                                               "33", "40", "41", "42", "43", "44"},
    "math.CO": {"05", "06"}, "math.AT": {"55", "57"}, "math.FA": {"46", "47"},
    "math.MP": {"81", "82", "83"}, "math.OA": {"46", "47"}, "math.LO": {"03"},
    "math.NA": {"65"}, "math.OC": {"49", "90"}, "math.QA": {"17", "16"},
    "math.RA": {"13", "16"}, "math.SP": {"47", "58"}, "math.ST": {"62"},
    "math.KT": {"19"}, "math.IT": {"94"}, "math.HO": {"01"},
    "math.GM": {"00"}, "math.GN": {"00"}, "math.CT": {"18"},
}
EXT = {
    "math.AG": {"11", "13", "32", "53", "18", "17", "20", "57", "58"},
    "math.NT": {"14", "22", "20", "05", "37", "33", "42", "11", "28", "60", "18"},
    "math.DS": {"34", "35", "28", "54", "11", "60", "76", "53", "58"},
    "math.DG": {"32", "51", "57", "49", "35", "58", "14", "83", "53"},
    "math.PR": {"82", "62", "28", "05", "37", "60", "35", "11", "65", "94"},
    "math.GR": {"22", "17", "57", "05", "20", "11", "14", "16", "55"},
    "math.AP": {"76", "49", "37", "58", "65", "34", "35", "60", "53", "82"},
    "math.RT": {"14", "17", "20", "16", "22", "11", "81", "18", "53"},
    "math.GT": {"55", "20", "51", "53", "14", "18", "58"},
    "math.SG": {"58", "14", "57", "35", "70", "53", "37"},
    "math.CV": {"31", "14", "35", "30", "32", "46", "11", "42"},
    "math.MG": {"53", "49", "30", "05", "52", "51", "28", "46", "60", "35", "37"},
    "math.CA": {"46", "47", "35", "11", "60", "65", "05", "34", "37", "42", "43"},
    "math.CO": {"52", "68", "11", "05", "06", "90", "60", "94", "14"},
    "math.AT": {"18", "20", "53", "55", "57", "19"},
    "math.FA": {"35", "28", "43", "47", "46", "34", "60", "65", "42"},
    "math.MP": {"35", "58", "81", "82", "83", "37", "46", "60", "53"},
    "math.OA": {"22", "81", "46", "47", "28", "43"},
    "math.LO": {"68", "06", "05", "11", "14", "18", "03", "20"},
    "math.NA": {"35", "68", "41", "49", "60", "65", "90"},
    "math.OC": {"65", "90", "93", "49", "35", "60", "68"},
    "math.QA": {"81", "20", "17", "16", "18", "57", "53"},
    "math.RA": {"17", "18", "13", "16", "20", "14"},
    "math.SP": {"35", "46", "47", "58", "81", "34", "60"},
    "math.ST": {"60", "68", "62", "65", "94", "37"},
    "math.KT": {"18", "55", "19", "14", "16"},
    "math.IT": {"68", "62", "94", "11", "05", "90"},
    "math.HO": {"34", "35", "01", "00"},
    "math.GM": {"97", "00", "26"}, "math.GN": {"26", "28", "00"},
    "math.CT": {"18", "55", "16", "20", "06"},
}

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
rows = con.execute(
    "SELECT pr.id, pr.arxiv_id, pr.label, pr.msc_primary, pr.self_contained,"
    "       e.primary_category "
    "FROM problems pr LEFT JOIN paper_extra e ON e.arxiv_id = pr.arxiv_id"
).fetchall()

tier = collections.Counter()
far = []
nocat = 0
for cid, aid, label, msc, sc, pcat in rows:
    if not pcat:
        nocat += 1
        continue
    core, ext = CORE.get(pcat, set()), EXT.get(pcat, set())
    if not core:
        continue
    m2 = (msc or "")[:2]
    if m2 in core:
        tier["core"] += 1
    elif m2 in ext:
        tier["extended"] += 1
    else:
        tier["far"] += 1
        far.append((cid, aid, label, msc, pcat, (sc or "")[:120].replace("\n", " ")))

tot = sum(tier.values())
print(f"cards with category: {tot} (no category: {nocat})")
for k in ("core", "extended", "far"):
    print(f"  {k}: {tier[k]} ({tier[k]/tot*100:.1f}%)")
print(f"\ncore+extended consistency: {(tier['core']+tier['extended'])/tot*100:.1f}%")

print("\nfar pairs (top 12):")
for k, v in collections.Counter((f[4], (f[3] or "")[:2]) for f in far).most_common(12):
    print(f"  {k[0]} -> MSC {k[1]}: {v}")

with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["card_id", "arxiv_id", "label", "msc_primary",
                "arxiv_category", "statement_preview"])
    w.writerows(far)
print(f"\nwrote {OUT}: {len(far)} rows")
