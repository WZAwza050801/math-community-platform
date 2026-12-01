#!/usr/bin/env python3
"""Ops audit — one-shot inventory of every resource the scheduler must arbitrate.

Read-only. Prints: machine load, disk, lanes, DB counters, API quota per vendor.
Never starts or stops anything.
"""
import json, os, sqlite3, subprocess, collections, time
from datetime import datetime

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
os.chdir(BASE)

def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception as e:
        return f"<{type(e).__name__}>"

print("=" * 66)
print("OPS AUDIT", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
print("=" * 66)

# ---------- 1. machine ----------
print("\n[1] MACHINE")
print("  loadavg :", sh("cat /proc/loadavg"))
print("  cpus    :", os.cpu_count())
print("  mem     :", sh("free -h | awk 'NR==2{print $3\"/\"$2}'"))
print("  disk    :", sh(f"df -h {BASE} | awk 'NR==2{{print $3\" used / \"$4\" free  (\"$5\")\"}}'"))

# ---------- 2. lanes ----------
print("\n[2] RUNNING LANES")
ps = sh("ps -eo pid,etime,cmd | grep -E 'run_pilot|m13_' | grep -v grep")
lanes = []
for line in ps.splitlines():
    if not line.strip():
        continue
    parts = line.split(None, 2)
    lanes.append((parts[0], parts[1], parts[2][:70]))
for pid, et, cmd in lanes:
    print(f"  {pid:>8} {et:>10}  {cmd}")
print(f"  total={len(lanes)}")

# ---------- 3. DB ----------
print("\n[3] DATABASE")
con = sqlite3.connect("file:db.sqlite3?mode=ro", uri=True)
n_papers = con.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
n_cards = con.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
n_canon = con.execute("SELECT COUNT(*) FROM problems WHERE canonical_uid IS NOT NULL").fetchone()[0]
print(f"  papers={n_papers}  cards={n_cards}  cards_with_canonical={n_canon}  orphan={n_cards-n_canon}")
print("  fetch_status:", dict(con.execute("SELECT fetch_status,COUNT(*) FROM papers GROUP BY fetch_status")))
try:
    print("  score dims:", dict(con.execute("SELECT dimension,COUNT(*) FROM score_aggregates GROUP BY dimension")))
except Exception as e:
    print("  score dims: <none>", e)

# batch completion
for f in ["next_batch_v2_0929.json"]:
    p = os.path.join(BASE, f)
    if os.path.exists(p):
        b = json.load(open(p, encoding="utf-8"))
        st = {r[0]: r[1] for r in con.execute("SELECT arxiv_id,fetch_status FROM papers")}
        c = collections.Counter(st.get(x["arxiv_id"], "NOT_STARTED") for x in b)
        done = c.get("extracted", 0) + c.get("no_fulltext", 0)
        print(f"  {f}: total={len(b)} done={done} remaining={len(b)-done}  {dict(c)}")

# ---------- 4. M13 ----------
print("\n[4] M13 PIPELINE")
RUN = os.path.join(BASE, "runs", "m13-v1")
ATT = os.path.join(RUN, "attempts")
if os.path.isdir(ATT):
    fs = os.listdir(ATT)
    att = collections.defaultdict(set)
    for fn in fs:
        try:
            u, t = fn.replace(".json", "").split("__")
            att[u].add(t)
        except ValueError:
            pass
    vd = collections.defaultdict(set)
    n_v = 0
    vp = os.path.join(RUN, "verdicts.jsonl")
    if os.path.exists(vp):
        for l in open(vp, encoding="utf-8"):
            if l.strip():
                d = json.loads(l)
                vd[d["uid"]].add(str(d.get("traj")))
                n_v += 1
    pending = sum(len(v) for v in att.values()) - n_v
    print(f"  attempts  : {len(fs)} files / {len(att)} problems / {sum(1 for v in att.values() if len(v)>=3)} complete")
    print(f"  verdicts  : {n_v} lines / {len(vd)} problems")
    print(f"  UNJUDGED  : {pending} trajectories")
    # per-engine mix
    eng = collections.Counter()
    mod = collections.Counter()
    for fn in fs:
        try:
            d = json.load(open(os.path.join(ATT, fn), encoding="utf-8"))
            eng[d.get("engine", "?")] += 1
            mod[d.get("model", "?")] += 1
        except Exception:
            pass
    print("  engines:", dict(eng), " models:", dict(mod))
try:
    tj = json.load(open(os.path.join(RUN, "targets.json"), encoding="utf-8"))
    print(f"  targets.json: {len(tj)} problems")
except Exception as e:
    print("  targets.json: <missing>", e)

# ---------- 5. API quota ----------
print("\n[5] API QUOTA (probe, endpoints only — no keys printed)")
import urllib.request, urllib.error

def probe(url, key, model, payload=None):
    body = payload or {"model": model, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 16}
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=40)
        d = json.loads(r.read())
        return f"OK  {r.status}  {time.time()-t:.1f}s  resp={(d.get('choices',[{}])[0].get('message',{}).get('content','') or '')[:20]!r}"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}  {e.read()[:110].decode(errors='replace')}"
    except Exception as e:
        return f"{type(e).__name__} {str(e)[:70]}"

# load keys from common files
keyfiles = [".env", ".qds_key", ".glm_keys", "keys.json"]
found = {}
for kf in keyfiles:
    p = os.path.join(BASE, kf)
    if not os.path.exists(p):
        continue
    txt = open(p, encoding="utf-8").read()
    for line in txt.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if any(s in k.upper() for s in ("KEY", "TOKEN")) and v and v not in found.values():
                found[k] = v
print(f"  key env vars found: {list(found.keys())}")

GLM_URL = "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions"
QF_URL = "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions"
for name, val in found.items():
    U = name.upper()
    if "QDS" in U or "QF" in U or "QIANFAN" in U:
        print(f"  [{name}] qianfan/deepseek-v4-pro -> {probe(QF_URL, val, 'deepseek-v4-pro')}")
    elif "GLM" in U or "BIGMODEL" in U:
        print(f"  [{name}] bigmodel/glm-5.3 -> {probe(GLM_URL, val, 'glm-5.3')}")
    else:
        print(f"  [{name}] (unclassified, skipped probe)")

print("\n" + "=" * 66)
print("END AUDIT")
