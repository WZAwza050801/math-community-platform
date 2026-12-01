# _probe_kimi.py - inspect kimi-k3 response shape
import json, urllib.request, urllib.error

key = open(r"D:/数学研究平台开发/open_problem_db/pilot/.kimi_key").read().strip()
print("key prefix:", key[:8])

body = {"model": "kimi-k3",
        "messages": [{"role": "user", "content": "What is 2+2? Answer briefly."}],
        "max_tokens": 100}
req = urllib.request.Request(
    "https://api.kimi.com/coding/v1/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
)
try:
    r = json.load(urllib.request.urlopen(req, timeout=120))
    msg = r["choices"][0]["message"]
    print("finish:", r["choices"][0].get("finish_reason"))
    print("message keys:", list(msg.keys()))
    print("content:", repr((msg.get("content") or "")[:100]))
    print("reasoning_content:", repr((msg.get("reasoning_content") or "")[:100]))
    print("usage:", r.get("usage"))
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read()[:200])
