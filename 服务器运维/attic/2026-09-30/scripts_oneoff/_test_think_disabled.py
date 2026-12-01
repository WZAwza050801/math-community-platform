# _test_coding_ep.py - probe lite key on coding endpoint with thinking disabled
import json, urllib.request, urllib.error, re

env = open(".env").read()
key = re.search(r'GLM_CODING_LITE_KEY\s*=\s*["\']?([A-Za-z0-9.\-]+)', env).group(1)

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
    print("coding endpoint + disabled: OK finish=", r["choices"][0].get("finish_reason"))
except urllib.error.HTTPError as e:
    print("coding endpoint + disabled: HTTP", e.code, e.read()[:150])
