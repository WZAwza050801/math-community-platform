#!/usr/bin/env python3
"""Repair the M13 verifier: (a) drop parse_fail rows so they get re-judged,
(b) harden the judge call so it stops producing them.

Two failure modes found:
  1. empty content  -> max_tokens=400 too tight once the model preamble-izes
  2. JSONDecodeError -> rationale contains raw newlines/quotes; the naive
     r"\{[^}]*\}" regex also stops at the FIRST '}' so nested/多行 breaks it

Fixes: max_tokens 400->900, strip fences, greedy JSON span, one retry.
"""
import json, os, re, shutil
from datetime import datetime

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
RUN = os.path.join(BASE, "runs", "m13-v1")
V = os.path.join(BASE, "m13_verify.py")
VP = os.path.join(RUN, "verdicts.jsonl")

# ---------- (a) clean parse_fail ----------
rows = [json.loads(l) for l in open(VP, encoding="utf-8") if l.strip()]
bad = [r for r in rows if r.get("level") is None]
good = [r for r in rows if r.get("level") is not None]
print(f"verdicts={len(rows)}  valid={len(good)}  parse_fail={len(bad)}")
if bad:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(VP, VP + f".bak_{ts}")
    with open(VP, "w", encoding="utf-8") as f:
        for r in good:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"dropped {len(bad)} parse_fail rows; backup {VP}.bak_{ts}")
print(f"remaining valid verdicts: {len(good)}")

# ---------- (b) harden the judge ----------
src = open(V, encoding="utf-8").read()
ts = datetime.now().strftime("%Y%m%d_%H%M%S")
bak = V + f".bak_{ts}"
shutil.copy2(V, bak)
print("script backup:", bak)

if "_robust_json" in src:
    print("patch already applied — skipping rewrite")
else:
    # 1) bigger output budget
    n = src.count('"max_tokens": 400')
    src = src.replace('"max_tokens": 400', '"max_tokens": 900')
    print(f"max_tokens 400 -> 900 ({n} site)")

    # 2) inject a robust extractor
    helper = '''

def _robust_json(txt):
    """Pull a JSON object out of a chatty model reply. Tolerates fences,
    preamble, trailing prose and raw control chars inside strings."""
    if not txt:
        return None
    s = txt.strip()
    s = re.sub(r"^```(?:json)?\\s*", "", s)
    s = re.sub(r"\\s*```$", "", s)
    # greedy span from first { to LAST } in the candidate region
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return None
    cand = s[i:j + 1]
    for attempt in (cand, re.sub(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f]", " ", cand)):
        try:
            return json.loads(attempt)
        except Exception:
            pass
    # last resort: quote the two string fields manually
    try:
        lv = re.search(r'"level"\\s*:\\s*"?(\\d)"?', cand)
        ra = re.search(r'"rationale"\\s*:\\s*"(.*?)"\\s*,\\s*"red_flags"', cand, re.S)
        rf = re.search(r'"red_flags"\\s*:\\s*"(.*?)"\\s*\\}', cand, re.S)
        if lv:
            return {"level": int(lv.group(1)),
                    "rationale": ra.group(1) if ra else "",
                    "red_flags": rf.group(1) if rf else ""}
    except Exception:
        pass
    return None

'''
    src = src.replace("\ndef verify(item, att):", helper + "\ndef verify(item, att):", 1)

    # 3) use it, with one retry on empty/parse failure
    old_call = '''    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.load(r)
    txt = d["choices"][0]["message"]["content"] or ""
    m = re.search(r"\\{[^}]*\\}", txt, re.S)
    if not m:
        return {"level": None, "rationale": "parse_fail", "raw": txt[:150]}
    j = json.loads(m.group(0))
    lv = j.get("level")
    try:
        lv = int(lv)
        if not 0 <= lv <= 4: lv = None
    except Exception:
        lv = None
    return {"level": lv, "rationale": str(j.get("rationale", ""))[:120],
            "red_flags": str(j.get("red_flags", ""))[:120]}'''
    new_call = '''    for _try in range(2):
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.load(r)
        txt = (d["choices"][0]["message"]["content"] or "").strip()
        j = _robust_json(txt)
        if j is not None:
            lv = j.get("level")
            try:
                lv = int(lv)
                if not 0 <= lv <= 4: lv = None
            except Exception:
                lv = None
            if lv is not None:
                return {"level": lv, "rationale": str(j.get("rationale", ""))[:120],
                        "red_flags": str(j.get("red_flags", ""))[:120]}
    return {"level": None, "rationale": "parse_fail", "raw": txt[:200]}'''
    if old_call in src:
        src = src.replace(old_call, new_call, 1)
        print("verify() logic replaced (robust parse + 1 retry, 180s timeout)")
    else:
        print("!! verify() body not matched — patch skipped, inspect manually")

    open(V, "w", encoding="utf-8").write(src)
    print("wrote", V)

# syntax check
import subprocess
r = subprocess.run(["python3", "-m", "py_compile", V], capture_output=True, text=True)
print("compile:", "OK" if r.returncode == 0 else r.stderr[:300])
