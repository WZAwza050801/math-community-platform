import json, sqlite3, os
P = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
conn = sqlite3.connect(f"{P}/db.sqlite3")
done = {r[0] for r in conn.execute("SELECT arxiv_id FROM papers WHERE fetch_status='extracted'")}
cands = json.load(open(f"{P}/batch400.json", encoding="utf-8"))
cache_dir = f"{P}/latex_cache"
cached = set()
for f in os.listdir(cache_dir):
    stem = f.rsplit(".", 1)[0] if f.endswith(".ar5iv.txt") else f[:-4]
    if f.endswith(".tex") or f.endswith(".ar5iv.txt"):
        cached.add(stem.replace("_", "/"))
undone_cached = [c for c in cands if c["arxiv_id"] not in done and c["arxiv_id"].replace("/", "_") in {s.replace("/", "_") for s in cached}]
b400 = {c["arxiv_id"] for c in json.load(open(f"{P}/batch400.json", encoding="utf-8"))}
b400_undone_cached = [c for c in undone_cached if c["arxiv_id"] in b400]
print(f"candidates={len(cands)} done={len(done)} cache_files={len(cached)}")
print(f"undone_cached_total={len(undone_cached)}  undone_cached_in_batch400={len(b400_undone_cached)}")
print(f"undone_cached_outside_batch400={len(undone_cached) - len(b400_undone_cached)}")
