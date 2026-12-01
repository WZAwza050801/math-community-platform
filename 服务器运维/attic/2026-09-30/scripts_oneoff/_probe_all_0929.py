#!/usr/bin/env python3
"""Probe every API lane the scheduler could draw from. Read-only, ~16 tokens each.

Hard rule: only token-plan / subscription endpoints. Never touch metered balance.
Prints status per (vendor, model). Keys never printed.
"""
import json, os, time, urllib.request, urllib.error

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)

# ---- endpoints: name -> (url, model, kind)  kind: plan=quota subscription, metered=DO NOT USE
CANDS = [
    ("glm-team",   "GLM_CODING_TEAM_KEY",  "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions", "glm-5.3",           "plan"),
    ("glm-team2",  "GLM_CODING_TEAM2_KEY", "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions", "glm-5.3",           "plan"),
    ("glm-lite",   "GLM_CODING_LITE_KEY",  "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions", "glm-5.3",           "plan"),
    ("qf-dsv4pro", "QIANFAN_KEY",          "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions", "deepseek-v4-pro", "plan"),
    ("qf-kimi26",  "QIANFAN_KEY",          "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions", "kimi-k2.6",        "plan"),
    ("qf-glm53",   "QIANFAN_KEY",          "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions", "glm-5.3",          "plan"),
    ("bl-qwen38",  "BAILIAN_TOKENPLAN_KEY","https://token-plan.cn-beijing.maas.aliyuncs.com/v1/chat/completions", "qwen3.8-max",      "plan"),
    ("kimi-k3",    "KIMI_CODING_KEY",      "https://api.kimi.com/coding/v1/chat/completions",            "kimi-k3",           "plan"),
]

# load every KEY-ish env from .env and loose key files
env = {}
for f in [".env", ".qds_key", ".qf_key", ".keys"]:
    p = os.path.join(BASE, f)
    if not os.path.exists(p):
        continue
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if len(line) < 8 and len(line.split("=", 1)[1]) > 200:  # bare key file
            env.setdefault("QIANFAN_KEY", line)
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if v and k not in env:
            env[k] = v
# a file that is just a raw key
for f in [".qds_key", ".qf_key"]:
    p = os.path.join(BASE, f)
    if os.path.exists(p):
        txt = open(p, encoding="utf-8").read().strip()
        if txt and "\n" not in txt and "=" not in txt:
            env.setdefault("QIANFAN_KEY", txt)

def probe(url, key, model):
    body = {"model": model, "messages": [{"role": "user", "content": "Reply with: ok"}], "max_tokens": 8}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=45)
        d = json.loads(r.read())
        txt = (d.get("choices", [{}])[0].get("message", {}).get("content", "") or "").strip()[:24]
        return f"OK   {time.time()-t:>5.1f}s  out={txt!r}", True
    except urllib.error.HTTPError as e:
        raw = e.read()[:160].decode(errors="replace")
        try:
            msg = json.loads(raw).get("error", {}).get("message", raw)
        except Exception:
            msg = raw
        return f"HTTP {e.code}  {msg[:90]}", False
    except Exception as e:
        return f"{type(e).__name__} {str(e)[:60]}", False

print("=" * 78)
print("API LANE PROBE  (plan = subscription quota, safe to spend)")
print("=" * 78)
avail = []
for name, envkey, url, model, kind in CANDS:
    key = env.get(envkey)
    if not key:
        print(f"  {name:<12} {model:<18} -- no key ({envkey})")
        continue
    if kind != "plan":
        print(f"  {name:<12} {model:<18} -- SKIPPED: metered billing")
        continue
    st, ok = probe(url, key, model)
    print(f"  {name:<12} {model:<18} {st}")
    if ok:
        avail.append((name, envkey, url, model))

print("\nUSABLE LANES:", len(avail))
for a in avail:
    print("   ", a[0], "->", a[3], f"({a[1]})")
json.dump([{"name": a[0], "env": a[1], "url": a[2], "model": a[3]} for a in avail],
          open("api_lanes_0929.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\nwrote api_lanes_0929.json")
