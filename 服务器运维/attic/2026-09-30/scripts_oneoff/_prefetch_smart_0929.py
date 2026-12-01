"""Probe + fetch sources for papers whose cache is missing, locally.

For each id:
  1. try export.arxiv.org/e-print  -> 200 & >200B : save raw as src_dl/<stem>.bin
  2. else try ar5iv HTML           -> 200 & not the "No content available" stub
                                      & text >3000 : save as src_dl/<stem>.html
  3. else                          -> unavailable (no full text obtainable)

Writes:
  src_dl/<stem>.bin    raw arXiv e-print payload (server parses it)
  src_dl/<stem>.html   ar5iv HTML (server converts to text)
  src_unavailable_0929.json   ids with no obtainable full text
"""

import json
import os
import re
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
IDS = os.path.join(BASE, "cache_missing_0929.json")
OUTDIR = os.path.join(BASE, "src_dl")
UNAVAIL = os.path.join(BASE, "src_unavailable_0929.json")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
GAP = 1.0

os.makedirs(OUTDIR, exist_ok=True)
items = json.load(open(IDS, encoding="utf-8"))


def stem_of(aid):
    return aid.replace("/", "_")


def html_text(h):
    t = re.sub(r'<script.*?</script>', ' ', h, flags=re.S)
    t = re.sub(r'<style.*?</style>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


ok_bin = ok_html = unavail = skip = 0
bad = []
t0 = time.time()
for i, aid in enumerate(items, 1):
    stem = stem_of(aid)
    binp = os.path.join(OUTDIR, stem + ".bin")
    htmlp = os.path.join(OUTDIR, stem + ".html")
    if os.path.exists(binp) or os.path.exists(htmlp):
        skip += 1
        continue

    got = False
    # 1. e-print
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            f'https://export.arxiv.org/e-print/{aid}', headers=UA), timeout=45)
        data = r.read()
        if len(data) > 200:
            open(binp, 'wb').write(data)
            ok_bin += 1
            got = True
            print(f"  [{i}] {aid} e-print {len(data):,}B", flush=True)
    except urllib.error.HTTPError as e:
        pass
    except Exception:
        pass
    if got:
        time.sleep(GAP)
        continue
    time.sleep(GAP)

    # 2. ar5iv
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            f'https://ar5iv.labs.arxiv.org/html/{aid}', headers=UA), timeout=45)
        h = r.read().decode('utf-8', 'replace')
        txt = html_text(h)
        if 'No content available' in h[:4000] or len(txt) < 3000:
            unavail += 1
            bad.append(aid)
            print(f"  [{i}] {aid} ar5iv stub/short ({len(txt)} chars)", flush=True)
        else:
            open(htmlp, 'w', encoding='utf-8').write(h)
            ok_html += 1
            print(f"  [{i}] {aid} ar5iv {len(txt):,} chars", flush=True)
    except urllib.error.HTTPError as e:
        unavail += 1
        bad.append(aid)
        print(f"  [{i}] {aid} ar5iv HTTP {e.code}", flush=True)
    except Exception as e:
        unavail += 1
        bad.append(aid)
        print(f"  [{i}] {aid} ar5iv {type(e).__name__}", flush=True)
    time.sleep(GAP)

    if i % 10 == 0:
        el = time.time() - t0
        print(f"[{i}/{len(items)}] bin={ok_bin} html={ok_html} "
              f"unavail={unavail} skip={skip} elapsed={el:.0f}s", flush=True)

json.dump(bad, open(UNAVAIL, 'w', encoding='utf-8'), ensure_ascii=False)
print(f"DONE bin={ok_bin} html={ok_html} unavail={unavail} skip={skip} "
      f"elapsed={time.time()-t0:.0f}s", flush=True)
print("unavailable written to", UNAVAIL, flush=True)
