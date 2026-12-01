import json, sqlite3, os
os.chdir("/home/user/Wholeworks/wanganan/math_openproblem/pilot")
conn = sqlite3.connect("db.sqlite3")
conn.row_factory = sqlite3.Row
rows = conn.execute("""
  select cp.canonical_uid, cs.statement_en, cs.statement_quality,
         p.msc_primary as msc, p.pub_year, p.paper_time_status, p.current_status
  from canonical_problem cp
  join canonical_statement cs on cs.canonical_uid = cp.canonical_uid
  join problems p on p.id = cp.rep_card_id
  where p.paper_time_status = 'open_at_paper_time'
    and cs.statement_quality >= 0.7""").fetchall()
pool = []
for r in rows:
    d = dict(r)
    if d["statement_en"] and len(d["statement_en"]) >= 200:
        pool.append(d)
print("qualifying pool:", len(pool))
by_status = {}
for d in pool:
    by_status[d["current_status"]] = by_status.get(d["current_status"], 0) + 1
print("current_status mix:", by_status)
json.dump(pool, open("m13_pool_qualified.json", "w", encoding="utf-8"), ensure_ascii=False)
