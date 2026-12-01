#!/usr/bin/env python3
"""Drop parse_fail verdicts so the verifier re-judges them, then relaunch it.

A parse_fail row still counts as 'done' for m13_verify.py (it keys on
(uid, traj)), so without purging those trajectories are never retried.
"""
import json, os, shutil, subprocess
from datetime import datetime

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)
VP = os.path.join(BASE, "runs", "m13-v1", "verdicts.jsonl")

rows = [json.loads(l) for l in open(VP, encoding="utf-8") if l.strip()]
bad = [r for r in rows if r.get("level") is None]
good = [r for r in rows if r.get("level") is not None]
print(f"verdicts={len(rows)} valid={len(good)} parse_fail={len(bad)}")

if bad:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(VP, VP + f".bak_{ts}")
    with open(VP, "w", encoding="utf-8") as f:
        for r in good:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"purged {len(bad)} -> {len(good)} remain")

# relaunch the verifier so it trails the still-running solver
n = subprocess.run("ps -eo cmd | grep -F 'm13_verify.py' | grep -v grep | wc -l",
                   shell=True, capture_output=True, text=True).stdout.strip()
if n != "0":
    print("verifier already running")
else:
    subprocess.run(["bash", "-c",
                    "cd %s && setsid nohup python3 -u m13_verify.py 99999 "
                    ">> logs/m13_verify2_0929.log 2>&1 < /dev/null &" % BASE], timeout=60)
    print("verifier relaunched")
