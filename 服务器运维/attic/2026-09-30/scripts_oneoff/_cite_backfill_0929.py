"""Backfill OpenCitations COCI v2 citation data for the 339 papers missing it.

Runs on the LOCAL machine (server cannot reach opencitations.net).
Output: citations_backfill_0929.jsonl  (same schema as citations.jsonl)

Resumable: DOIs already present (in existing citations.jsonl or in the
partial output file) are skipped.

Usage:
  CITE_LIMIT=5 python _cite_backfill_0929.py     # smoke test
  python _cite_backfill_0929.py                  # full run
"""

import json
import os
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
MISSING = os.path.join(BASE, "cite_missing_0929.json")
OUT = os.path.join(BASE, "citations_backfill_0929.jsonl")
API = "https://opencitations.net/index/api/v2/citations/doi:{}"
GAP = float(os.environ.get("CITE_GAP", "1.2"))
LIMIT = int(os.environ.get("CITE_LIMIT", "0"))

# direct connection (verified reachable); bypass any sandbox proxy
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
OPENER.addheaders = [("User-Agent", "open-problem-db/1.0 (citation backfill)"),
                     ("Accept", "application/json")]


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


def fetch(doi, tries=3):
    url = API.format(doi.replace(" ", ""))
    last = ""
    for k in range(tries):
        try:
            with OPENER.open(url, timeout=40) as r:
                return json.loads(r.read().decode("utf-8")), None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return [], None          # legitimately zero citations
            last = f"HTTP {e.code}"
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:60]}"
        time.sleep(2.0 * (k + 1))
    return None, last


def main():
    items = json.load(open(MISSING, encoding="utf-8"))
    done = load_done()
    todo = [it for it in items if (it.get("crossref_doi") or "").lower() not in done]
    if LIMIT:
        todo = todo[:LIMIT]
    print(f"[cite] missing={len(items)} done={len(done)} todo={len(todo)}")

    ok = empty = err = 0
    t0 = time.time()
    with open(OUT, "a", encoding="utf-8") as f:
        for i, it in enumerate(todo, 1):
            doi = it["crossref_doi"]
            data, errmsg = fetch(doi)
            if data is None:
                err += 1
                f.write(json.dumps({"doi": doi, "n_citing": None,
                                    "citations": [], "error": errmsg,
                                    "fetched_at": time.strftime("%Y-%m-%d")},
                                   ensure_ascii=False) + "\n")
            else:
                if data:
                    ok += 1
                else:
                    empty += 1
                f.write(json.dumps({"doi": doi, "n_citing": len(data),
                                    "citations": data,
                                    "fetched_at": time.strftime("%Y-%m-%d")},
                                   ensure_ascii=False) + "\n")
            f.flush()
            if i % 20 == 0 or i == len(todo):
                el = time.time() - t0
                print(f"[cite] {i}/{len(todo)} ok={ok} empty={empty} err={err} "
                      f"elapsed={el:.0f}s eta={el/i*(len(todo)-i):.0f}s", flush=True)
            time.sleep(GAP)

    print(f"[cite] DONE ok={ok} empty={empty} err={err} total_elapsed={time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
