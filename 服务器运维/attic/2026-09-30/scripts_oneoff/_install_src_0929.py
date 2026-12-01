"""Install locally downloaded sources into latex_cache, using run_pilot's own
parsers so the cached files are byte-identical to what the pipeline produces.

  src_dl/<stem>.bin   raw arXiv e-print  -> latex_cache/<stem>.tex
  src_dl/<stem>.html  ar5iv HTML         -> latex_cache/<stem>.ar5iv.txt
  src_unavailable_0929.json              -> papers marked no_fulltext

Usage:  python3 _install_src_0929.py [--mark-unavailable]
"""

import json
import os
import sqlite3
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import run_pilot as rp  # noqa: E402

SRC = os.path.join(BASE, "src_dl")
UNAVAIL = os.path.join(BASE, "src_unavailable_0929.json")
MARK = "--mark-unavailable" in sys.argv

con = sqlite3.connect(os.path.join(BASE, "db.sqlite3"))
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA busy_timeout=60000")

n_tex = n_html = n_empty = n_err = 0
t0 = time.time()
for name in sorted(os.listdir(SRC)):
    p = os.path.join(SRC, name)
    stem, ext = os.path.splitext(name)
    aid = stem
    if ext == ".bin":
        payload = open(p, "rb").read()
        try:
            docs = rp.extract_tex_docs(payload)
            full = rp.assemble(docs) if docs else ""
        except Exception as e:
            print(f"  {name}: parse error {type(e).__name__}: {e}")
            n_err += 1
            continue
        if full.strip():
            (rp.LATEX_CACHE / f"{stem}.tex").write_text(full, encoding="utf-8")
            n_tex += 1
            print(f"  {aid}: tex {len(full):,} chars")
        else:
            n_empty += 1
            print(f"  {aid}: assembly empty")
    elif ext == ".html":
        h = open(p, encoding="utf-8", errors="replace").read()
        txt = rp.html_to_text(h)
        if len(txt) > 3000:
            (rp.LATEX_CACHE / f"{stem}.ar5iv.txt").write_text(txt, encoding="utf-8")
            n_html += 1
            print(f"  {aid}: ar5iv {len(txt):,} chars")
        else:
            n_empty += 1
            print(f"  {aid}: ar5iv too short ({len(txt)})")

print(f"\n[install] tex={n_tex} ar5iv={n_html} empty={n_empty} err={n_err} "
      f"elapsed={time.time()-t0:.0f}s")

if MARK and os.path.exists(UNAVAIL):
    ids = json.load(open(UNAVAIL, encoding="utf-8"))
    n = 0
    for aid in ids:
        cur = con.execute(
            "SELECT fetch_status FROM papers WHERE arxiv_id=?", (aid,)).fetchone()
        if cur is None:
            con.execute(
                "INSERT INTO papers (arxiv_id, journal, pub_year, fetch_status,"
                " error, extracted_at) VALUES (?,'',0,'no_fulltext',?, '')",
                (aid, "source unobtainable: arXiv e-print 403/406 and ar5iv "
                      "returns 'No content available'"))
            n += 1
        elif cur[0] in ("", "crashed", "extract_failed"):
            con.execute(
                "UPDATE papers SET fetch_status='no_fulltext', error=? "
                "WHERE arxiv_id=?",
                ("source unobtainable: arXiv e-print 403/406 and ar5iv "
                 "'No content available'", aid))
            n += 1
    con.commit()
    print(f"[install] marked no_fulltext: {n}/{len(ids)}")

print("[install] integrity:",
      con.execute("PRAGMA integrity_check").fetchone()[0])
