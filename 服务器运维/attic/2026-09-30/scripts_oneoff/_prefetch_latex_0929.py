"""Pre-download LaTeX sources into latex_cache for the next batch (no LLM, no DB writes).

Reuses run_pilot.fetch_fulltext() so the cache format is byte-identical to what
the extraction pipeline expects (latex_cache/<arxiv_id with / -> _>.tex).
The pipeline sorts cached papers first, so prefetching directly speeds it up.

Reads:  next_batch_v2_0929.json
Writes: latex_cache/*.tex   (nothing else)

Usage:
  PREFETCH_LIMIT=5 python3 _prefetch_latex_0929.py    # smoke
  nohup python3 -u _prefetch_latex_0929.py > prefetch.log 2>&1 &
"""

import json
import os
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

# rate-limit before the import reads it (module-level constant)
os.environ.setdefault("ARXIV_GAP", "4")

import run_pilot as rp  # noqa: E402

BATCH = os.path.join(BASE, "next_batch_v2_0929.json")
LIMIT = int(os.environ.get("PREFETCH_LIMIT", "0"))
START = int(os.environ.get("PREFETCH_START", "0"))


def cached(aid):
    stem = aid.replace("/", "_")
    p = rp.LATEX_CACHE / f"{stem}.tex"
    return p.exists() and len(p.read_text(encoding="utf-8", errors="replace")) > 1500


def main():
    items = json.load(open(BATCH, encoding="utf-8"))
    items = items[START:]
    if LIMIT:
        items = items[:LIMIT]
    print(f"[prefetch] candidates={len(items)} start={START} limit={LIMIT}", flush=True)

    ok = skip = fail = 0
    t0 = time.time()
    for i, it in enumerate(items, 1):
        aid = it["arxiv_id"]
        if cached(aid):
            skip += 1
            print(f"  [{i}] {aid} cached", flush=True)
            continue
        try:
            txt, src = rp.fetch_fulltext(aid)
        except Exception as e:
            txt, src = None, f"{type(e).__name__}: {str(e)[:60]}"
        if txt and len(txt) > 1500:
            ok += 1
            print(f"  [{i}] {aid} OK {len(txt):,} chars via {src}", flush=True)
        else:
            fail += 1
            print(f"  [{i}] {aid} FAIL {src}", flush=True)
        if i % 25 == 0:
            el = time.time() - t0
            print(f"[prefetch] {i}/{len(items)} ok={ok} skip={skip} fail={fail} "
                  f"elapsed={el:.0f}s eta={el/i*(len(items)-i):.0f}s", flush=True)

    print(f"[prefetch] DONE ok={ok} skip={skip} fail={fail} "
          f"elapsed={time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
