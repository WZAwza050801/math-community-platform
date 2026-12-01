import json, urllib.request, time, os, sys
os.chdir("/home/user/Wholeworks/wanganan/math_openproblem/pilot")
os.environ.setdefault("GLM_KEYS", open(".qianfan_key").read().strip())
import run_pilot as rp

cand = json.load(open("batch400_server.json"))[0]
stem = cand["arxiv_id"].replace("/", "_")
path = f"latex_cache/{stem}.tex"
if not os.path.exists(path):
    path = f"latex_cache/{stem}.ar5iv.txt"
latex = open(path, encoding="utf-8", errors="ignore").read()
print("cand:", cand["arxiv_id"], "| latex chars:", len(latex), flush=True)
prompt = (rp.EXTRACT_PROMPT
          .replace("{title}", cand["crossref_title"])
          .replace("{authors}", ", ".join(cand.get("authors", [])[:6]))
          .replace("{journal}", cand["journal_name"])
          .replace("{year}", str(cand["pub_year"]))
          .replace("{arxiv_id}", cand["arxiv_id"])
          .replace("{latex}", rp.truncate_source(latex)))
print("prompt chars:", len(prompt), flush=True)
key = open(".qianfan_key").read().strip()
body = json.dumps({"model": "glm-5.3", "messages": [{"role": "user", "content": prompt}],
                   "max_tokens": 4096, "temperature": 0.1, "thinking": {"type": "disabled"}}).encode()
req = urllib.request.Request("https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions",
                             data=body, headers={"Authorization": "Bearer " + key,
                                                 "Content-Type": "application/json"})
t0 = time.time()
try:
    r = json.load(urllib.request.urlopen(req, timeout=300))
    u = r.get("usage", {})
    print("REAL PROMPT OK %.0fs in=%s out=%s" % (time.time()-t0, u.get("prompt_tokens"), u.get("completion_tokens")))
except Exception as e:
    print("REAL PROMPT:", type(e).__name__, "after %.0fs" % (time.time()-t0), str(e)[:120])
