#!/usr/bin/env python3
"""Fix: fetch_fulltext() burns ~2x110s on dead arXiv channels for papers whose
ONLY local cache is the ar5iv text.

Why it hurts:
  * main() sorts the queue with _has_cache(), which accepts .tex OR .ar5iv.txt,
    so ar5iv-only papers land at the FRONT of the queue.
  * fetch_fulltext() however only short-circuits on .tex. For an ar5iv-only
    paper it then tries export.arxiv.org and arxiv.org/src -- both of which
    time out on this host (no route to arXiv) -- before finally falling back to
    the ar5iv file it already has on disk.
  * Measured cost: 12 remaining papers x ~220s = ~44 min of lane time, and
    because they sort early, whole lanes appear frozen right after launch.

Fix: when no .tex exists but a valid ar5iv cache does, take it immediately.
Gated by ARXIV_SKIP_IF_AR5IV (default 1) so a host WITH arXiv access can still
prefer a real LaTeX source by setting it to 0.
"""
import os, shutil, subprocess
from datetime import datetime

BASE = "/home/user/Wholeworks/wanganan/math_openproblem/pilot"
P = os.path.join(BASE, "run_pilot.py")
src = open(P, encoding="utf-8").read()

ts = datetime.now().strftime("%Y%m%d_%H%M%S")
bak = P + f".bak_ar5iv_{ts}"
shutil.copy2(P, bak)
print("backup:", bak)

if "ARXIV_SKIP_IF_AR5IV" in src:
    print("patch already present — nothing to do")
else:
    anchor = """    if tex_cache.exists():
        txt = tex_cache.read_text(encoding="utf-8", errors="replace")
        if len(txt) > 1500:
            return txt, "cache-latex"
"""
    assert anchor in src, "anchor not found — run_pilot.py layout changed"

    inject = anchor + """
    # No LaTeX source on disk, but we do hold an HTML-derived fallback.
    # This host has no working route to arXiv (e-print and /src both time out),
    # so trying them first burns ~2x110s for a guaranteed miss. Take the
    # fallback now. Set ARXIV_SKIP_IF_AR5IV=0 on a host with arXiv access to
    # keep preferring a real LaTeX source.
    if os.environ.get("ARXIV_SKIP_IF_AR5IV", "1") == "1" and html_cache.exists():
        txt = html_cache.read_text(encoding="utf-8", errors="replace")
        if len(txt) > 3000:
            return txt, "cache-ar5iv"
"""
    src = src.replace(anchor, inject, 1)
    open(P, "w", encoding="utf-8").write(src)
    print("patched: ar5iv-cache shortcut inserted before the download loop")

r = subprocess.run(["python3", "-m", "py_compile", P], capture_output=True, text=True)
print("compile:", "OK" if r.returncode == 0 else r.stderr[:400])
