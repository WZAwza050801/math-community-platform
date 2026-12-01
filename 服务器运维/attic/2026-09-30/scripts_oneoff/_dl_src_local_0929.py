"""Download raw arXiv e-print payloads locally (server cannot reach arXiv).

Saves raw bytes as src_dl/<arxiv_id with / -> _>.bin -- parsing is left to the
server side so it reuses run_pilot.extract_tex_docs() and stays byte-identical
to what the pipeline itself would have cached.

Usage:  python _dl_src_local_0929.py
"""

import json
import os
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
IDS = os.path.join(BASE, "cache_missing_0929.json")
OUTDIR = os.path.join(BASE, "src_dl")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
GAP = 1.5
LIMIT = int(os.environ.get("DL_LIMIT", "0"))

os.makedirs(OUTDIR, exist_ok=True)
items = json.load(open(IDS, encoding="utf-8"))
if LIMIT:
    items = items[:LIMIT]

ok = fail = skip = 0
t0 = time.time()
for i, aid in enumerate(items, 1):
    stem = aid.replace("/", "_")
    dest = os.path.join(OUTDIR, stem + ".bin")
    if os.path.exists(dest) and os.path.getsize(dest) > 500:
        skip += 1
        continue
    url = f"https://export.arxiv.org/e-print/{aid}"
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        if len(data) < 200:
            print(f"  [{i}] {aid} too small ({len(data)}B) - skipped", flush=True)
            fail += 1
            continue
        open(dest, "wb").write(data)
        ok += 1
    except Exception as e:
        fail += 1
        print(f"  [{i}] {aid} FAIL {type(e).__name__}: {str(e)[:60]}", flush=True)
    if i % 10 == 0 or i == len(items):
        el = time.time() - t0
        print(f"[{i}/{len(items)}] ok={ok} fail={fail} skip={skip} "
              f"elapsed={el:.0f}s", flush=True)
    time.sleep(GAP)

print(f"DONE ok={ok} fail={fail} skip={skip} elapsed={time.time()-t0:.0f}s")
