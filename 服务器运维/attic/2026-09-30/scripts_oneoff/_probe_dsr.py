# Probe deepseek-reasoner viability for M13 (no secrets printed)
import json, urllib.request, urllib.error, re

env = open(r"D:/数学研究平台开发/open_problem_db/pilot/.env").read()
key = re.search(r'DEEPSEEK_API_KEY\s*=\s*["\']?([A-Za-z0-9._\-]+)', env).group(1)

body = json.dumps({
    "model": "deepseek-reasoner",
    "messages": [{"role": "user", "content": "Prove that sqrt(2) is irrational. Be brief."}],
    "max_tokens": 4000,
}).encode()
req = urllib.request.Request(
    "https://api.deepseek.com/chat/completions", data=body,
    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
try:
    r = json.load(urllib.request.urlopen(req, timeout=180))
    ch = r["choices"][0]
    u = r.get("usage", {})
    print("OK finish:", ch.get("finish_reason"),
          "| content_len:", len(ch["message"].get("content") or ""),
          "| reasoning_tok:", u.get("completion_tokens_details", {}).get("reasoning_tokens"),
          "| total_tok:", u.get("total_tokens"),
          "| latency_s: n/a")
    # print balance context if present
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read()[:300])
except Exception as e:
    print("FAIL:", type(e).__name__, str(e)[:200])
