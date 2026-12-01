import json, sqlite3, os
P = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
conn = sqlite3.connect(f"{P}/db.sqlite3")
done = {r[0] for r in conn.execute("SELECT arxiv_id FROM papers WHERE fetch_status='extracted'")}
b400 = json.load(open(f"{P}/batch400.json", encoding="utf-8"))
retry = []
for c in b400:
    if c["arxiv_id"] in done:
        continue
    stem = c["arxiv_id"].replace("/", "_")
    if os.path.exists(f"{P}/latex_cache/{stem}.tex") or os.path.exists(f"{P}/latex_cache/{stem}.ar5iv.txt"):
        retry.append(c)
json.dump(retry, open(f"{P}/batch_retry.json", "w", encoding="utf-8"))
print("retry queue:", len(retry), [c["arxiv_id"] for c in retry])
