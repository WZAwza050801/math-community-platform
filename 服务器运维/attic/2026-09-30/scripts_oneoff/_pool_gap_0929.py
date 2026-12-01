"""Read-only audit: how much of the paper pool is still unprocessed."""
import json, os, sqlite3, collections

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "db.sqlite3")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

papers = {r[0]: r[1] for r in con.execute("SELECT arxiv_id, fetch_status FROM papers")}
print("papers in DB:", len(papers))
print("fetch_status:", dict(con.execute(
    "SELECT fetch_status, COUNT(*) FROM papers GROUP BY fetch_status")))

for name in ["next_batch.json", "candidates.json", "batch400.json", "batch_retry.json"]:
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        continue
    try:
        b = json.load(open(p))
    except Exception as e:
        print(name, "load fail", e); continue
    if not isinstance(b, list):
        continue
    ids = [x.get("arxiv_id") for x in b if x.get("arxiv_id")]
    in_db = [i for i in ids if i in papers]
    done = [i for i in in_db if papers[i] == "extracted"]
    todo = [i for i in ids if i not in papers]
    print(f"\n{name}: total={len(ids)} in_db={len(in_db)} extracted={len(done)} "
          f"not_in_db={len(todo)}")
    if name == "next_batch.json":
        print("  journal of not_in_db:",
              dict(collections.Counter(
                  [x.get("journal") for x in b
                   if x.get("arxiv_id") not in papers])))
        yrs = [x.get("year") or x.get("pub_year") for x in b
               if x.get("arxiv_id") not in papers]
        print("  year range:", min(yrs), "-", max(yrs))

print("\ncards total:", con.execute("SELECT COUNT(*) FROM problem_card").fetchone()[0])
print("cards with canonical:", con.execute(
    "SELECT COUNT(*) FROM problem_card WHERE canonical_uid IS NOT NULL").fetchone()[0])
