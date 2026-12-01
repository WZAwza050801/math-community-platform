# _probe_local_glm.py - see what the GLM coding endpoint actually returns for the local key
import json, urllib.request, urllib.error

key = open(r"D:/数学研究平台开发/open_problem_db/pilot/.glm_key").read().strip()
print("key prefix:", key[:8])

body = {"model": "glm-5.3",
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 16,
        "thinking": {"type": "disabled"}}
req = urllib.request.Request(
    "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
)
try:
    r = json.load(urllib.request.urlopen(req, timeout=60))
    print("OK finish:", r.get("choices", [{}])[0].get("finish_reason"))
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read()[:200])
except Exception as e:
    print(type(e).__name__, str(e)[:200])
