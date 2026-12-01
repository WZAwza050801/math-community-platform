"""Concurrent backfill of OpenCitations COCI v2 data (v2: parallel + resumable).

Same output file as v1 (citations_backfill_0929.jsonl), same schema.
Resumable: DOIs already present in the output are skipped.
Writes are single-threaded (main thread) so the file never gets interleaved.

Usage:
  CITE_LIMIT=10 CITE_W=5 python _cite_backfill2_0929.py
"""

import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
MISSING = os.path.join(BASE, "cite_missing_0929.json")
OUT = os.path.join(BASE, "citations_backfill_0929.jsonl")
API = "https://opencitations.net/index/api/v2/citations/doi:{}"
W = int(os.environ.get("CITE_W", "5"))
LIMIT = int(os.environ.get("CITE_LIMIT", "0"))
UA = "open-problem-db/1.0 (citation backfill)"


def make_opener():
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    op.addheaders = [("User-Agent", UA), ("Accept", "application/json")]
    return op


LOCAL = threading_local = None  # placeholder (openers created per thread)


def fetch(doi, tries=3):
    url = API.format(doi.replace(" ", ""))
    op = make_opener()
    last = ""
    for k in range(tries):
        try:
            with op.open(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8")), None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return [], None
            last = f"HTTP {e.code}"
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:60]}"
        time.sleep(2.0 * (k + 1))
    return None, last


def load_done():
    done = set()
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for line in f:
                try:
                    done.add(json.loads(line)["doi"].lower())
                except Exception:
                    pass
    return done


def main():
    items = json.load(open(MISSING, encoding="utf-8"))
    done = load_done()
    todo = [it for it in items if (it.get("crossref_doi") or "").lower() not in done]
    if LIMIT:
        todo = todo[:LIMIT]
    print(f"[cite2] missing={len(items)} done={len(done)} todo={len(todo)} workers={W}",
          flush=True)

    ok = empty = err = 0
    t0 = time.time()
    with open(OUT, "a", encoding="utf-8") as f:
        with ThreadPoolExecutor(max_workers=W) as ex:
            futs = [(it, ex.submit(fetch, it["crossref_doi"])) for it in todo]
            for i, (it, fu) in enumerate(futs, 1):
                doi = it["crossref_doi"]
                data, errmsg = fu.result()
                if data is None:
                    err += 1
                    rec = {"doi": doi, "n_citing": None, "citations": [],
                           "error": errmsg, "fetched_at": time.strftime("%Y-%m-%d")}
                else:
                    if data:
                        ok += 1
                    else:
                        empty += 1
                    rec = {"doi": doi, "n_citing": len(data), "citations": data,
                           "fetched_at": time.strftime("%Y-%m-%d")}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if i % 20 == 0 or i == len(todo):
                    f.flush()
                    el = time.time() - t0
                    print(f"[cite2] {i}/{len(todo)} ok={ok} empty={empty} err={err} "
                          f"elapsed={el:.0f}s eta={el/i*(len(todo)-i):.0f}s", flush=True)
    print(f"[cite2] DONE ok={ok} empty={empty} err={err} "
          f"elapsed={time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
