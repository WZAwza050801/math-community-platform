"""Hook paper_extra_0929.jsonl (arXiv metadata) into the server DB.

Creates:
  paper_extra(arxiv_id, found, title, abstract, categories_json,
              primary_category, comment, journal_ref, arxiv_doi,
              published, updated, fetched_at)
  view v_paper_full  -- papers + abstract + arXiv category + citation stats

With --fill: backfills papers.arxiv_journal_ref ONLY where it is empty
(never overwrites existing values).

Usage:  python3 _hook_paper_extra_0929.py [--fill]
"""

import json
import os
import sqlite3
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
SRC = os.path.join(BASE, "paper_extra_0929.jsonl")
FILL = "--fill" in sys.argv


def main():
    t0 = time.time()
    con = sqlite3.connect(DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=60000")

    con.execute("DROP TABLE IF EXISTS paper_extra")
    con.execute("CREATE TABLE paper_extra ("
                " arxiv_id TEXT PRIMARY KEY, found INTEGER, title TEXT,"
                " abstract TEXT, categories_json TEXT, primary_category TEXT,"
                " comment TEXT, journal_ref TEXT, arxiv_doi TEXT,"
                " published TEXT, updated TEXT, fetched_at TEXT)")

    rows = []
    with open(SRC, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            rows.append((
                r.get("arxiv_id"), 1 if r.get("found") else 0, r.get("title", ""),
                r.get("abstract", ""), json.dumps(r.get("categories", []),
                                                  ensure_ascii=False),
                r.get("primary_category", ""), r.get("comment", ""),
                r.get("journal_ref", ""), r.get("arxiv_doi", ""),
                r.get("published", ""), r.get("updated", ""), r.get("fetched_at", ""),
            ))
    con.executemany("INSERT OR REPLACE INTO paper_extra VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    rows)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM paper_extra").fetchone()[0]
    nf = con.execute("SELECT COUNT(*) FROM paper_extra WHERE found=1").fetchone()[0]
    na = con.execute(
        "SELECT COUNT(*) FROM paper_extra WHERE abstract != ''").fetchone()[0]
    nc = con.execute(
        "SELECT COUNT(*) FROM paper_extra WHERE primary_category != ''").fetchone()[0]
    print(f"[extra] rows={n} found={nf} with_abstract={na} with_category={nc}")

    if FILL:
        cur = con.execute(
            "UPDATE papers SET arxiv_journal_ref = ("
            "  SELECT e.journal_ref FROM paper_extra e "
            "  WHERE e.arxiv_id = papers.arxiv_id AND e.journal_ref != '') "
            "WHERE (arxiv_journal_ref IS NULL OR arxiv_journal_ref = '') "
            "  AND EXISTS (SELECT 1 FROM paper_extra e2 "
            "              WHERE e2.arxiv_id = papers.arxiv_id "
            "                AND e2.journal_ref != '')")
        con.commit()
        print(f"[extra] backfilled arxiv_journal_ref: {cur.rowcount} rows")
        tot = con.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
        hav = con.execute(
            "SELECT COUNT(*) FROM papers "
            "WHERE arxiv_journal_ref IS NOT NULL AND arxiv_journal_ref != ''").fetchone()[0]
        print(f"[extra] arxiv_journal_ref coverage now: {hav}/{tot}")

    con.execute("DROP VIEW IF EXISTS v_paper_full")
    con.execute(
        "CREATE VIEW v_paper_full AS "
        "SELECT p.arxiv_id, p.journal, p.journal_name, p.pub_year, p.title,"
        "       p.crossref_doi, p.fetch_status, p.latex_chars,"
        "       e.abstract, e.primary_category, e.categories_json,"
        "       e.journal_ref AS arxiv_journal_ref_full,"
        "       COALESCE(s.n_total, 0) AS n_citations,"
        "       COALESCE(s.n_2021_2026, 0) AS n_cit_recent,"
        "       s.latest_citing,"
        "       (SELECT COUNT(*) FROM problems pr "
        "        WHERE pr.arxiv_id = p.arxiv_id) AS n_cards "
        "FROM papers p "
        "LEFT JOIN paper_extra e ON e.arxiv_id = p.arxiv_id "
        "LEFT JOIN paper_cite_stats s ON s.arxiv_id = p.arxiv_id")
    con.commit()
    v = con.execute("SELECT COUNT(*) FROM v_paper_full").fetchone()[0]
    print(f"[extra] view v_paper_full rows: {v}")

    print("[extra] top cited (with abstract):")
    for r in con.execute(
            "SELECT arxiv_id, n_citations, n_cards, substr(abstract,1,60) "
            "FROM v_paper_full ORDER BY n_citations DESC LIMIT 5"):
        print("   ", r[0], "cit=", r[1], "cards=", r[2], "|", r[3])

    ic = con.execute("PRAGMA integrity_check").fetchone()[0]
    print(f"[extra] integrity: {ic}  elapsed={time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
