"""Probe which coding-plan keys still have quota (never prints key material).

Reads .env itself on the server; prints only alias + outcome.
"""

import json
import os
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
GLM_BASE = "https://open.bigmodel.cn/api/coding/paas/v4"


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
aliases = [
    ("GLM_CODING_LITE_KEY", "lite"),
    ("GLM_CODING_TEAM_KEY", "team"),
    ("GLM_CODING_TEAM2_KEY", "team2"),
]
env.update(load_env(os.path.join(BASE, ".env")))
for k in os.environ:
    if k.startswith("GLM_CODING"):
        env.setdefault(k, os.environ[k])

payload = json.dumps({
    "model": "glm-5.3",
    "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
    "max_tokens": 8,
    "thinking": {"type": "disabled"},
}).encode()

for env_key, label in aliases:
    key = env.get(env_key, "")
    if not key:
        print(f"{label:<6} ({env_key}): NOT SET")
        continue
    req = urllib.request.Request(
        GLM_BASE + "/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = json.loads(r.read().decode("utf-8"))
            txt = body.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f"{label:<6}: OK  reply={txt[:20]!r}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")[:220]
        print(f"{label:<6}: HTTP {e.code}  {raw}")
    except Exception as e:
        print(f"{label:<6}: {type(e).__name__}: {str(e)[:90]}")
