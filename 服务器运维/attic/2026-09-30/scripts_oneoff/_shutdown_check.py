import os, sqlite3
os.chdir("/home/user/Wholeworks/wanganan/math_openproblem/pilot")
c = sqlite3.connect("db.sqlite3")
print("problems total:", c.execute("select count(*) from problems").fetchone()[0])
print("last 48h:", c.execute("select count(*) from problems where rowid > (select max(rowid)-5000 from problems) and id in (select id from problems order by rowid desc limit 2000)").fetchone()[0])
# more precise: schema for timestamp-ish column
cols = [r[1] for r in c.execute("pragma table_info(problems)")]
print("cols:", [c0 for c0 in cols if "time" in c0.lower() or "created" in c0.lower() or "date" in c0.lower()])
r = c.execute("select journal, count(*) n from problems group by journal order by n desc limit 6").fetchall()
print("by journal:", [(x[0][:20], x[1]) for x in r])
# rows added today: use rowid heuristic + pub check
r = c.execute("select count(*) from problems where rowid > (select min(rowid) from problems) + (select max(rowid)-min(rowid) from problems)*0 ").fetchone()
