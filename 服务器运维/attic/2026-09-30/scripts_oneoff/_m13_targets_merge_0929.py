#!/usr/bin/env python3
"""Merge m13_targets_v4.json (60, the live solver batch) into runs/m13-v1/targets.json
(50, what m13_verify.py reads), so the verifier can judge every attempt.

Union by uid; v4 wins on conflict (it is the batch actually being solved).
Backs up the original. Idempotent.
"""
import json, os, shutil, sys
from datetime import datetime

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
RUN = os.path.join(BASE, "runs", "m13-v1")
T50 = os.path.join(RUN, "targets.json")
V4 = os.path.join(BASE, "m13_targets_v4.json")

old = json.load(open(T50, encoding="utf-8"))
new = json.load(open(V4, encoding="utf-8"))
print("targets.json :", len(old))
print("v4           :", len(new))
print("v4 keys      :", sorted(new[0].keys()))

merged = {t["uid"]: t for t in old}
added = 0
overwritten = 0
for t in new:
    if t["uid"] in merged:
        if merged[t["uid"]] != t:
            overwritten += 1
        merged[t["uid"]] = t
    else:
        merged[t["uid"]] = t
        added += 1
out = list(merged.values())

# sanity: every target must carry a statement, else verifier produces garbage
no_stmt = [t["uid"] for t in out if not (t.get("statement") or "").strip()]
print(f"\nmerged={len(out)}  added={added}  overwritten={overwritten}")
print("missing statement:", len(no_stmt), no_stmt[:5])
if no_stmt:
    print("ABORT: refusing to write targets with empty statements")
    sys.exit(1)

ts = datetime.now().strftime("%Y%m%d_%H%M%S")
bak = T50 + f".bak_{ts}"
shutil.copy2(T50, bak)
json.dump(out, open(T50, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("backup:", bak)
print("wrote  :", T50, "->", len(out), "targets")

# re-check coverage against attempts
ATT = os.path.join(RUN, "attempts")
uids = set()
for fn in os.listdir(ATT):
    u = fn.replace(".json", "").split("__")[0]
    uids.add(u)
have = {t["uid"] for t in out}
print(f"\ncoverage: attempt uids={len(uids)} covered={len(uids & have)} missing={len(uids - have)}")
if uids - have:
    print("  STILL MISSING:", sorted(uids - have)[:10])
