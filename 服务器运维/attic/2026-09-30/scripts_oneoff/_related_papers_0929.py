"""Build a paper->paper relatedness graph from the citation data (no API).

Two edge kinds:
  cites    : a paper in the DB cites another paper in the DB (directed, weight 1)
  cocited  : two DB papers are cited by the same outside paper (undirected,
             weight = number of shared citers; only weight >= 2 is kept)

Creates:
  paper_relation(src_arxiv, dst_arxiv, kind, weight)
  view v_related_papers

Usage:  python3 _related_papers_0929.py
"""

import collections
import os
import sqlite3
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
MIN_COCIT = 2

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA busy_timeout=60000")
t0 = time.time()

doi2aid = {r[0].lower(): r[1] for r in con.execute(
    "SELECT crossref_doi, arxiv_id FROM papers WHERE crossref_doi != ''")}
print("papers with DOI:", len(doi2aid))

# ---------- load citation edges ----------
# cited_doi <- citing_doi  (citing may be an outside paper)
citing_of = collections.defaultdict(set)      # cited_doi -> {citing_doi}
direct = collections.Counter()                # (citer_in_corpus, cited_in_corpus)
n_rows = 0
for cited, citing in con.execute(
        "SELECT cited_doi, citing_doi FROM citations WHERE citing_doi != ''"):
    if not cited or not citing:
        continue
    n_rows += 1
    cl, gl = cited.lower(), citing.lower()
    citing_of[cl].add(gl)
    if cl in doi2aid and gl in doi2aid and gl != cl:
        direct[(gl, cl)] += 1
print("citation rows scanned:", n_rows)
print("in-corpus citation edges (cites):", len(direct))

# ---------- co-citation ----------
by_citer = collections.defaultdict(set)       # outside citer -> {cited in-corpus}
for cl, citers in citing_of.items():
    if cl not in doi2aid:
        continue
    aid = doi2aid[cl]
    for citer in citers:
        by_citer[citer].add(aid)

cocit = collections.Counter()
for citer, aids in by_citer.items():
    if len(aids) < 2:
        continue
    if len(aids) > 40:          # review-ish papers would explode the pair count
        continue
    a = sorted(aids)
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            cocit[(a[i], a[j])] += 1
cocit = {k: v for k, v in cocit.items() if v >= MIN_COCIT}
print(f"co-citation edges (weight>={MIN_COCIT}):", len(cocit))

# ---------- write ----------
con.execute("DROP TABLE IF EXISTS paper_relation")
con.execute("CREATE TABLE paper_relation ("
            " src_arxiv TEXT, dst_arxiv TEXT, kind TEXT, weight INTEGER)")
con.execute("CREATE INDEX idx_rel_src ON paper_relation(src_arxiv)")

rows = [(doi2aid[s], doi2aid[d], "cites", w) for (s, d), w in direct.items()]
rows += [(a, b, "cocited", w) for (a, b), w in cocit.items()]
con.executemany("INSERT INTO paper_relation VALUES (?,?,?,?)", rows)
con.commit()
print("paper_relation rows:", len(rows))

con.execute("DROP VIEW IF EXISTS v_related_papers")
con.execute(
    "CREATE VIEW v_related_papers AS "
    "SELECT r.src_arxiv, r.dst_arxiv, r.kind, r.weight,"
    "       p.journal, p.title, p.pub_year, p.crossref_doi,"
    "       (SELECT COUNT(*) FROM problems pr WHERE pr.arxiv_id = r.dst_arxiv) "
    "         AS dst_cards "
    "FROM paper_relation r JOIN papers p ON p.arxiv_id = r.dst_arxiv")
con.commit()

print("\ntop co-cited pairs:")
for r in con.execute(
        "SELECT src_arxiv, dst_arxiv, weight FROM paper_relation "
        "WHERE kind='cocited' ORDER BY weight DESC LIMIT 8"):
    print("   ", r[0], "<->", r[1], "shared citers:", r[2])

print("\ntop in-corpus citations:")
for r in con.execute(
        "SELECT src_arxiv, dst_arxiv FROM paper_relation "
        "WHERE kind='cites' LIMIT 8"):
    print("   ", r[0], "-> cites ->", r[1])

nd = con.execute(
    "SELECT COUNT(DISTINCT src_arxiv) FROM paper_relation").fetchone()[0]
print(f"\npapers with >=1 relation: {nd} / {len(doi2aid)}")
print("integrity:", con.execute("PRAGMA integrity_check").fetchone()[0],
      f"elapsed={time.time()-t0:.0f}s")
