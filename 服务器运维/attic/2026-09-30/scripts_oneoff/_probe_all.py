# _probe_all.py - probe every idle key line (never print secrets)
import json, urllib.request, urllib.error, re, os

env = open(r"D:/数学研究平台开发/open_problem_db/pilot/.env").read()

def get(name):
    m = re.search(name + r'\s*=\s*["\']?([A-Za-z0-9._\-]+)', env)
    return m.group(1) if m else None

def probe(label, url, key, model, max_tokens=16, extra=None):
    body = {"model": model, "messages": [{"role": "user", "content": "hi"}], "max_tokens": max_tokens}
    if extra:
        body.update(extra)
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=60))
        ch = (r.get("choices") or [{}])[0]
        return f"{label}: OK finish={ch.get('finish_reason')}"
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read()).get("error", {})
            return f"{label}: HTTP {e.code} {err.get('code')} {err.get('message','')[:60]}"
        except Exception:
            return f"{label}: HTTP {e.code}"
    except Exception as e:
        return f"{label}: {type(e).__name__} {str(e)[:80]}"

CODING = "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions"
# 1. team2 - new team seat, first in judge chain
k = get("GLM_CODING_TEAM2_KEY")
print("team2 prefix:", (k or "??")[:8])
if k:
    print(" ", probe("team2 glm-5.3 @coding", CODING, k, "glm-5.3"))
# 2. SiliconFlow - list models
k = get("SILICONFLOW_KEY")
print("siliconflow prefix:", (k or "??")[:8])
if k:
    req = urllib.request.Request("https://api.siliconflow.cn/v1/models",
                                 headers={"Authorization": "Bearer " + k})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=60))
        ids = [m["id"] for m in r.get("data", [])]
        interesting = [i for i in ids if any(t in i.lower() for t in ("kimi", "k2", "deepseek", "qwen3", "glm"))]
        print(f"  SF models: {len(ids)} total, hot ones: {interesting[:10]}")
    except urllib.error.HTTPError as e:
        print("  SF models: HTTP", e.code)
    except Exception as e:
        print("  SF models:", type(e).__name__, str(e)[:80])
# 3. DeepSeek
k = get("DEEPSEEK_API_KEY")
print("deepseek prefix:", (k or "??")[:8])
if k:
    print(" ", probe("deepseek-chat", "https://api.deepseek.com/chat/completions", k, "deepseek-chat"))
