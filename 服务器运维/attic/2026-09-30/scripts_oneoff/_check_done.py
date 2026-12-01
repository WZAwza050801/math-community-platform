import sqlite3, json, sys
db = sqlite3.connect("/home/user/Wholeworks/wanganan/math_openproblem/pilot/db.sqlite3")
cur = db.cursor()
tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]
print("tables:", tables)
# papers table: which batch400 arxiv_ids have extraction rows
cols = [r[1] for r in cur.execute("PRAGMA table_info(papers)")]
print("papers cols:", cols)
n = cur.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
print("papers rows:", n)
