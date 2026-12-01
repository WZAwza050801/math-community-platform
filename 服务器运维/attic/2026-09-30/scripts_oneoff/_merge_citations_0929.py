"""Merge citations_backfill_0929.jsonl into citations.jsonl (dedup by DOI).

Backs up the original to citations.jsonl.bak_0929 first.
Usage:  python3 _merge_citations_0929.py
"""

import json
import os
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(BASE, "citations.jsonl")
BAK = os.path.join(BASE, "citations.jsonl.bak_0929")
NEW = os.path.join(BASE, "citations_backfill_0929.jsonl")

if not os.path.exists(BAK):
    shutil.copy2(MAIN, BAK)
    print("backup ->", BAK)

have = set()
with open(MAIN, encoding="utf-8") as f:
    for line in f:
        try:
            r = json.loads(line)
            d = (r.get("doi") or "").lower()
            if d:
                have.add(d)
        except Exception:
            pass
print("existing DOIs:", len(have))

added = skipped = 0
with open(MAIN, "a", encoding="utf-8") as f:
    with open(NEW, encoding="utf-8") as g:
        for line in g:
            try:
                r = json.loads(line)
            except Exception:
                continue
            d = (r.get("doi") or "").lower()
            if not d or d in have:
                skipped += 1
                continue
            have.add(d)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            added += 1

print(f"added={added} skipped(dup)={skipped} total DOIs now={len(have)}")
