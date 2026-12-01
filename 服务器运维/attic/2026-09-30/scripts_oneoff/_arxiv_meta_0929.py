"""Backfill arXiv metadata (abstract / categories / journal_ref) for all papers.

Runs locally (arXiv API is reachable from here). Writes paper_extra_0929.jsonl.
Resumable: ids already in the output file are skipped.

arXiv API etiquette: one request per batch of 60 ids, 3s between requests.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.abspath(__file__))
IDS = os.path.join(BASE, "arxiv_ids_0929.json")
OUT = os.path.join(BASE, "paper_extra_0929.jsonl")
API = "http://export.arxiv.org/api/query"
BATCH = int(os.environ.get("ARX_BATCH", "60"))
GAP = float(os.environ.get("ARX_GAP", "3.0"))
LIMIT = int(os.environ.get("ARX_LIMIT", "0"))

NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
WS = re.compile(r"\s+")


def clean(s):
    return WS.sub(" ", (s or "")).strip()


def load_done():
    done = set()
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for line in f:
                try:
                    done.add(json.loads(line)["arxiv_id"])
                except Exception:
                    pass
    return done


def fetch_batch(ids, tries=3):
    q = urllib.parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})
    url = f"{API}?{q}"
    last = ""
    for k in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "open-problem-db/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read(), None
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:80]}"
            time.sleep(3.0 * (k + 1))
    return None, last


def parse(raw):
    """Return dict: arxiv_id_norm -> record."""
    root = ET.fromstring(raw)
    out = {}
    for e in root.findall("a:entry", NS):
        raw_id = clean(e.findtext("a:id", "", NS))          # .../abs/1902.02884v2
        m = re.search(r"/abs/(.+)$", raw_id)
        if not m:
            continue
        aid_v = m.group(1)
        base = re.sub(r"v\d+$", "", aid_v)
        cats = [c.get("term") for c in e.findall("a:category", NS)]
        pc = e.find("arxiv:primary_category", NS)
        comment = clean(e.findtext("arxiv:comment", "", NS))
        jref = clean(e.findtext("arxiv:journal_ref", "", NS))
        doi = clean(e.findtext("arxiv:doi", "", NS))
        out[base] = {
            "arxiv_id": base,
            "arxiv_id_versioned": aid_v,
            "title": clean(e.findtext("a:title", "", NS)),
            "abstract": clean(e.findtext("a:summary", "", NS)),
            "categories": cats,
            "primary_category": pc.get("term") if pc is not None else "",
            "comment": comment,
            "journal_ref": jref,
            "arxiv_doi": doi,
            "published": clean(e.findtext("a:published", "", NS))[:10],
            "updated": clean(e.findtext("a:updated", "", NS))[:10],
            "fetched_at": time.strftime("%Y-%m-%d"),
        }
    return out


def main():
    items = json.load(open(IDS, encoding="utf-8"))
    done = load_done()
    todo = [i for i in items if i["arxiv_id"] not in done]
    if LIMIT:
        todo = todo[:LIMIT]
    print(f"[arx] total={len(items)} done={len(done)} todo={len(todo)}", flush=True)

    got = miss = 0
    t0 = time.time()
    nb = (len(todo) + BATCH - 1) // BATCH
    with open(OUT, "a", encoding="utf-8") as f:
        for b in range(nb):
            chunk = todo[b * BATCH:(b + 1) * BATCH]
            raw, err = fetch_batch([c["arxiv_id"] for c in chunk])
            if raw is None:
                print(f"  batch {b+1}/{nb} FAILED {err}", flush=True)
                continue
            recs = parse(raw)
            wanted = {re.sub(r"v\d+$", "", c["arxiv_id"]): c for c in chunk}
            for base, c in wanted.items():
                r = recs.get(base)
                if r is None:
                    miss += 1
                    f.write(json.dumps({"arxiv_id": c["arxiv_id"], "found": False,
                                        "journal": c["journal"],
                                        "fetched_at": time.strftime("%Y-%m-%d")},
                                       ensure_ascii=False) + "\n")
                    continue
                got += 1
                r["found"] = True
                r["db_journal"] = c["journal"]
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            el = time.time() - t0
            print(f"  batch {b+1}/{nb} got={got} miss={miss} elapsed={el:.0f}s", flush=True)
            time.sleep(GAP)

    print(f"[arx] DONE got={got} miss={miss} elapsed={time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
