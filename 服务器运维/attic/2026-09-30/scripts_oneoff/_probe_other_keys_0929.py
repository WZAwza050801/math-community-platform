"""Probe non-GLM providers for available quota (never prints key material)."""

import json
import os
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))


def load_env(path):
    d = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        pass
    return d


env = load_env(os.path.join(BASE, ".env"))
try:
    env["QIANFAN_KEY"] = open(os.path.join(BASE, ".qianfan_key"),
                              encoding="utf-8").read().strip()
except Exception:
    pass

PROBES = [
    ("qianfan / deepseek-v4-pro",
     "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions",
     "QIANFAN_KEY", "deepseek-v4-pro"),
    ("qianfan / kimi-k2.6",
     "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions",
     "QIANFAN_KEY", "kimi-k2.6"),
    ("siliconflow / Qwen2.5-7B",
     "https://api.siliconflow.cn/v1/chat/completions",
     "SILICONFLOW_KEY", "Qwen/Qwen2.5-7B-Instruct"),
    ("bailian tokenplan / qwen3.8-max",
     "https://token-plan.cn-beijing.maas.aliyuncs.com/v1/chat/completions",
     "BAILIAN_TOKENPLAN_KEY", "qwen3.8-max"),
]

for label, url, env_key, model in PROBES:
    key = env.get(env_key, "")
    if not key:
        print(f"{label:<34}: KEY NOT SET ({env_key})")
        continue
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply: ok"}],
        "max_tokens": 8,
    }).encode()
    req = urllib.request.Request(
        url, data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            body = json.loads(r.read().decode("utf-8"))
            txt = body.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"{label:<34}: OK  {txt[:24]!r}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")[:160]
        print(f"{label:<34}: HTTP {e.code}  {raw}")
    except Exception as e:
        print(f"{label:<34}: {type(e).__name__}: {str(e)[:70]}")
