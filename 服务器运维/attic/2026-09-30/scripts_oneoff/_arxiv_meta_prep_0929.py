"""Export all paper arxiv_ids (+ what is missing) for the arXiv metadata backfill."""
import json, os, sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
OUT = os.path.join(BASE, "arxiv_ids_0929.json")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
rows = con.execute(
    "SELECT arxiv_id, journal, pub_year, arxiv_journal_ref, source_kind FROM papers"
).fetchall()
items = [{"arxiv_id": r[0], "journal": r[1], "pub_year": r[2],
          "has_ref": bool(r[3]), "source_kind": r[4]} for r in rows]
json.dump(items, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
print("exported", len(items))
print("missing arxiv_journal_ref:", sum(1 for i in items if not i["has_ref"]))
