# _struggle_probe.py - real paper + real extraction prompt, probe 4 engine lanes.
# Answers ONE question per lane: can it produce a COMPLETE parseable JSON card
# set from a full-size extraction prompt, and how long does it take?
import json, os, sys, time, urllib.request

OB = "D:/数学研究平台开发/open_problem_db/pilot"
sys.path.insert(0, OB)
os.chdir(OB)
os.environ.setdefault("GLM_KEYS", open(f"{OB}/.qglm_key").read().strip())  # import safety only
import run_pilot as rp

OUT_LOG = f"{OB}/_struggle_results.jsonl"

# ---------- pick a median-size cached paper from batch400 ----------
cands = json.load(open(f"{OB}/batch400.json", encoding="utf-8"))
sized = []
for c in cands:
    stem = c["arxiv_id"].replace("/", "_")
    for ext in (".tex", ".ar5iv.txt"):
        p = f"{OB}/latex_cache/{stem}{ext}"
        if os.path.exists(p):
            sized.append((os.path.getsize(p), p, c))
            break
sized.sort()
size, path, cand = sized[len(sized) // 2]
latex = open(path, encoding="utf-8", errors="ignore").read()
print(f"PAPER: {cand['arxiv_id']} ({cand['pub_year']}) latex={len(latex):,} chars "
      f"(median of {len(sized)} cached)", flush=True)

def build_prompt(budget=None):
    lx = rp.truncate_source(latex) if budget is None else rp.truncate_source(latex, budget=budget)
    return (rp.EXTRACT_PROMPT
            .replace("{title}", cand["crossref_title"])
            .replace("{authors}", ", ".join(cand.get("authors", [])[:6]))
            .replace("{journal}", cand["journal_name"])
            .replace("{year}", str(cand["pub_year"]))
            .replace("{arxiv_id}", cand["arxiv_id"])
            .replace("{latex}", lx))

# ---------- engine configs ----------
QF_KEY = open(f"{OB}/.qglm_key").read().strip()
KM_KEY = open(f"{OB}/.kimi_key").read().strip()
ARK_KEY = open(f"{OB}/.ark_key").read().strip()
QF_URL = "https://qianfan.baidubce.com/v2/tokenplan/personal/chat/completions"

ENGINES = [
    {"name": "qfan_dsv4pro", "url": QF_URL, "key": QF_KEY, "model": "deepseek-v4-pro",
     "max_tokens": 16384, "extra": {"temperature": 0.1}},
    {"name": "qfan_kimi26", "url": QF_URL, "key": QF_KEY, "model": "kimi-k2.6",
     "max_tokens": 16384, "extra": {"temperature": 0.1}},
    {"name": "kimi_k3", "url": "https://api.kimi.com/coding/v1/chat/completions",
     "key": KM_KEY, "model": "kimi-k3", "max_tokens": 32768, "extra": {"temperature": 0.1}},
    {"name": "volc_doubao", "url": "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
     "key": ARK_KEY, "model": "doubao-seed-2-1-pro-260628", "max_tokens": 16384, "extra": {}},
]

def probe(eng, budget=None, timeout=900):
    prompt = build_prompt(budget)
    est_in = len(prompt) / 3.5
    print(f"\n=== {eng['name']} | model={eng['model']} prompt={len(prompt):,} chars "
          f"(~{est_in/1000:.0f}k tok) max_tokens={eng['max_tokens']} "
          f"budget={'full' if budget is None else budget}", flush=True)
    body = {"model": eng["model"], "messages": [{"role": "user", "content": prompt}],
            "max_tokens": eng["max_tokens"]}
    body.update(eng["extra"])
    req = urllib.request.Request(eng["url"], data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + eng["key"],
                                          "Content-Type": "application/json"})
    t0 = time.time()
    rec = {"engine": eng["name"], "model": eng["model"], "prompt_chars": len(prompt),
           "budget": budget, "paper": cand["arxiv_id"]}
    try:
        r = json.load(urllib.request.urlopen(req, timeout=timeout))
        dt = time.time() - t0
        u = r.get("usage", {})
        ch = ((r.get("choices") or [{}])[0])
        msg = ch.get("message") or {}
        content = msg.get("content") or ""
        rc = (msg.get("reasoning_content") or "")
        parsed = rp.parse_json_loose(content)
        nprob = len(parsed.get("problems", [])) if isinstance(parsed, dict) else None
        rec.update(latency=round(dt), in_tok=u.get("prompt_tokens"),
                   out_tok=u.get("completion_tokens"), finish=ch.get("finish_reason"),
                   content_chars=len(content), reasoning_chars=len(rc),
                   parse_ok=parsed is not None, n_problems=nprob)
        if isinstance(parsed, dict):
            rec.labels = [p.get("label") for p in parsed.get("problems", [])][:12]
        # keep first 400 chars for eyeballing
        rec.sample = content[:400]
        open(f"{OB}/_struggle_{eng['name']}.json", "w", encoding="utf-8").write(content)
    except Exception as e:
        rec.update(error=f"{type(e).__name__}: {str(e)[:160]}",
                   latency=round(time.time() - t0))
    print(json.dumps({k: rec.get(k) for k in
          ("latency", "in_tok", "out_tok", "finish", "content_chars", "reasoning_chars",
           "parse_ok", "n_problems", "error")}, ensure_ascii=False), flush=True)
    with open(OUT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec

# ---------- run ----------
print(f"start {time.strftime('%H:%M:%S')}", flush=True)
for eng in ENGINES:
    rec = probe(eng)
    # Qianfan windows are tight (~104k usable): if full budget failed, retry smaller
    if eng["name"].startswith("qfan") and (rec.get("error") or not rec.get("parse_ok")):
        print(f"--- {eng['name']} retry with MAX_CHARS=170000 ---", flush=True)
        probe(eng, budget=170000, timeout=900)
print(f"\nDONE {time.strftime('%H:%M:%S')} -> {OUT_LOG}", flush=True)
