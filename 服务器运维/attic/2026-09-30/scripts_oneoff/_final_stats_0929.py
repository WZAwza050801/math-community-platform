"""One-shot database portrait: paper / card / canonical / citation coverage.

Read-only. Prints an ASCII dashboard used for reporting.
"""

import collections
import json
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)


def q(sql, args=()):
    return con.execute(sql, args).fetchone()[0]


print("=" * 62)
print("OPEN PROBLEM DB -- DATA PORTRAIT")
print("=" * 62)

# ---- papers
np_ = q("SELECT COUNT(*) FROM papers")
print(f"\n[PAPERS] {np_}")
print("  fetch_status:", dict(con.execute(
    "SELECT fetch_status, COUNT(*) FROM papers GROUP BY fetch_status")))
print("  by journal:", dict(con.execute(
    "SELECT journal, COUNT(*) FROM papers GROUP BY journal ORDER BY 2 DESC")))
yrs = con.execute("SELECT MIN(pub_year), MAX(pub_year) FROM papers").fetchone()
print(f"  year range: {yrs[0]} - {yrs[1]}")

# ---- extra metadata
try:
    ne = q("SELECT COUNT(*) FROM paper_extra")
    na = q("SELECT COUNT(*) FROM paper_extra WHERE abstract != ''")
    nc = q("SELECT COUNT(*) FROM paper_extra WHERE primary_category != ''")
    print(f"\n[PAPER EXTRA / arXiv metadata] {ne} rows")
    print(f"  with abstract: {na} ({na/max(1,np_)*100:.1f}% of papers)")
    print(f"  with arXiv category: {nc} ({nc/max(1,np_)*100:.1f}%)")
    print("  top categories:", con.execute(
        "SELECT primary_category, COUNT(*) FROM paper_extra "
        "WHERE primary_category != '' GROUP BY 1 ORDER BY 2 DESC LIMIT 8").fetchall())
except Exception as e:
    print("\n[PAPER EXTRA] n/a", e)

# ---- citations
try:
    ncit = q("SELECT COUNT(*) FROM citations")
    nps = q("SELECT COUNT(*) FROM paper_cite_stats")
    nzero = q("SELECT COUNT(*) FROM paper_cite_stats WHERE n_total > 0")
    print(f"\n[CITATIONS] rows={ncit:,}")
    print(f"  papers with cite stats: {nps}/{np_} ({nps/max(1,np_)*100:.1f}%)")
    print(f"  papers with >=1 citation: {nzero} ({nzero/max(1,nps)*100:.1f}% of known)")
    tot = q("SELECT COALESCE(SUM(n_total),0) FROM paper_cite_stats")
    print(f"  total citations recorded: {tot:,}")
    print("  most cited:", con.execute(
        "SELECT arxiv_id, n_total FROM paper_cite_stats "
        "ORDER BY n_total DESC LIMIT 5").fetchall())
except Exception as e:
    print("\n[CITATIONS] n/a", e)

# ---- cards
ncard = q("SELECT COUNT(*) FROM problems")
print(f"\n[CARDS] {ncard:,}")
print("  label:", dict(con.execute(
    "SELECT label, COUNT(*) FROM problems GROUP BY label ORDER BY 2 DESC")))
print("  paper_time_status:", dict(con.execute(
    "SELECT paper_time_status, COUNT(*) FROM problems "
    "GROUP BY paper_time_status ORDER BY 2 DESC")))
ncanon = q("SELECT COUNT(*) FROM problems WHERE canonical_uid IS NOT NULL")
print(f"  with canonical_uid: {ncanon:,}/{ncard:,} "
      f"({ncanon/max(1,ncard)*100:.1f}%)")
print("  distinct msc_primary:", q(
    "SELECT COUNT(DISTINCT msc_primary) FROM problems"))

# ---- canonical
print(f"\n[CANONICAL] clusters={q('SELECT COUNT(*) FROM canonical_problem'):,}")
print(f"  statements={q('SELECT COUNT(*) FROM canonical_statement'):,}")
print("  review_state:", dict(con.execute(
    "SELECT review_state, COUNT(*) FROM canonical_statement "
    "GROUP BY review_state ORDER BY 2 DESC")))

# ---- scores
try:
    ns = q("SELECT COUNT(*) FROM score_aggregates")
    print(f"\n[SCORES] rows={ns:,}")
    print("  dimension:", dict(con.execute(
        "SELECT dimension, COUNT(*) FROM score_aggregates GROUP BY dimension")))
    print("  confidence_state:", dict(con.execute(
        "SELECT confidence_state, COUNT(*) FROM score_aggregates "
        "GROUP BY confidence_state ORDER BY 2 DESC")))
except Exception as e:
    print("\n[SCORES] n/a", e)

print("\n" + "=" * 62)
