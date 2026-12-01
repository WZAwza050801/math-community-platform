import json, sqlite3, os
P = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
conn = sqlite3.connect(f"{P}/db.sqlite3")
done = {r[0] for r in conn.execute("SELECT arxiv_id FROM papers WHERE fetch_status='extracted'")}
cands = json.load(open(f"{P}/batch400.json", encoding="utf-8"))
for c in cands:
    stem = c["arxiv_id"].replace("/", "_")
    if c["arxiv_id"] in done:
        continue
    if os.path.exists(f"{P}/latex_cache/{stem}.tex") or os.path.exists(f"{P}/latex_cache/{stem}.ar5iv.txt"):
        json.dump([c], open(f"{P}/batch_smoke.json", "w", encoding="utf-8"))
        print("SMOKE PAPER:", c["arxiv_id"], "| done_total:", len(done))
        break
else:
    print("NO UNDONE CACHED PAPER FOUND; done:", len(done))
