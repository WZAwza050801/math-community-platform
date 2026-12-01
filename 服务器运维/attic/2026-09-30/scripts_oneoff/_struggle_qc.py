# _struggle_qc.py - single deepseek-v4-pro call, save raw JSON for quality check
import json, os, sys, time, urllib.request

OB = "D:/数学研究平台开发/open_problem_db/pilot"
sys.path.insert(0, OB)
os.chdir(OB)
os.environ.setdefault("GLM_KEYS", "x")
import run_pilot as rp

cands = json.load(open(f"{OB}/batch400.json", encoding="utf-8"))
sized = []
for c in cands:
    stem = c["arxiv_id"].replace("/", "_")
    for ext in (".tex", ".ar5iv.txt"):
        p = f"{OB}/latex_cache/{stem}{ext}"
        if os.path.exists(p):
            sized.append((os.path.getsize(p), p, c)); break
sized.sort()
size, path, cand = sized[len(sized) // 2]
latex = open(path, encoding="utf-8", errors="ignore").read()
prompt = (rp.EXTRACT_PROMPT
          .replace("{title}", cand["crossref_title"])
          .replace("{authors}", ", ".join(cand.get("authors", [])[:6]))
          .replace("{journal}", cand["journal_name"])
          .replace("{year}", str(cand["pub_year"]))
          .replace("{arxiv_id}", cand["arxiv_id"])
          .replace("{latex}", rp.truncate_source(latex)))
key = open(f"{OB}/.qglm_key").read().strip()
MODEL = sys.argv[1] if len(sys.argv) > 1 else "deepseek-v4-pro"
body = json.dumps({"model": MODEL,
                   "messages": [{"role": "user", "content": prompt}],
                   "max_tokens": 16384, "temperature": 0.1}).encode()
req = urllib.request.Request(
    "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions",
    data=body, headers={"Authorization": "Bearer " + key,
                        "Content-Type": "application/json"})
t0 = time.time()
r = json.load(urllib.request.urlopen(req, timeout=900))
print(f"latency {time.time()-t0:.0f}s")
ch = r["choices"][0]["message"]
content = ch.get("content") or ""
open(f"{OB}/_struggle_qc_raw.json", "w", encoding="utf-8").write(content)
d = rp.parse_json_loose(content)
print("parse_ok:", d is not None, "| n_problems:", len((d or {}).get("problems", [])))
for p in (d or {}).get("problems", []):
    print()
    print("--- label:", p.get("label"), "| status:", p.get("paper_time_status"),
          "| msc:", p.get("msc_primary"), "| diff:", p.get("difficulty_hint"))
    print("QUOTE :", p.get("original_quote", "")[:180].replace("\n", " "))
    print("SELF  :", p.get("self_contained", "")[:220].replace("\n", " "))
    print("CHECK :", p.get("self_check", ""))
    print("FLAG  :", p.get("flag_for_human", "")[:100])
    print("UNC   :", p.get("uncertainty_notes", "")[:100])
