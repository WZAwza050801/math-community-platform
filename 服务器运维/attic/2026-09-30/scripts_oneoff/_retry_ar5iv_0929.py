"""ar5iv fallback for the ids still missing a cache entry after install."""
import json
import os
import re
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
IDS = os.path.join(BASE, "still_missing_0929.json")
OUT = os.path.join(BASE, "src_dl2")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
os.makedirs(OUT, exist_ok=True)
items = json.load(open(IDS, encoding="utf-8"))


def text_of(h):
    t = re.sub(r'<script.*?</script>', ' ', h, flags=re.S)
    t = re.sub(r'<style.*?</style>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


ok = bad = 0
bads = []
for i, aid in enumerate(items, 1):
    stem = aid.replace("/", "_")
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            f'https://ar5iv.labs.arxiv.org/html/{aid}', headers=UA), timeout=45)
        h = r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        print(f"  [{i}] {aid} ar5iv HTTP {e.code}", flush=True)
        bad += 1
        bads.append(aid)
        time.sleep(1.0)
        continue
    except Exception as e:
        print(f"  [{i}] {aid} {type(e).__name__}", flush=True)
        bad += 1
        bads.append(aid)
        time.sleep(1.0)
        continue
    txt = text_of(h)
    if 'No content available' in h[:4000] or len(txt) < 3000:
        print(f"  [{i}] {aid} stub/short ({len(txt)})", flush=True)
        bad += 1
        bads.append(aid)
    else:
        open(os.path.join(OUT, stem + ".html"), "w", encoding="utf-8").write(h)
        print(f"  [{i}] {aid} OK {len(txt):,} chars", flush=True)
        ok += 1
    time.sleep(1.0)

json.dump(bads, open(os.path.join(BASE, "final_unavailable_0929.json"), "w",
                     encoding="utf-8"), ensure_ascii=False)
print(f"DONE ok={ok} unavailable={bad}", flush=True)
