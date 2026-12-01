"""Retrieve only current, source-backed macros for a failing reading title."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import digest, readonly
from site_app.problem_macro_extract import ARXIV, MACRO, normalize_body
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_source_macro_l188 import _static_body

FORMAT = 'research-title-math-scan-l188-v1'
KIND = 'source_macro_exact_l188_batch_v1'
PRIMITIVES = {r'\def', r'\gdef', r'\edef', r'\xdef', r'\let', r'\newcommand',
              r'\renewcommand', r'\providecommand', r'\mathbb', r'\mathcal', r'\mathrm'}


def title_macros(*, audit: Path, uid: str, revision: int, title: str, statement: str,
                 provenance: str, source_urls: list[str]) -> dict[str, str]:
    """Fail closed unless the audit, title, source and earlier provenance agree."""
    try:
        info = json.loads(provenance)
        if not isinstance(info, dict) or info.get('kind') != KIND:
            return {}
        arxiv, paper_sha, definitions = info.get('arxiv'), info.get('paper_sha256'), info.get('definitions')
        if (not isinstance(arxiv, str) or not ARXIV.fullmatch(arxiv)
                or not isinstance(paper_sha, str) or not re.fullmatch(r'[0-9a-f]{64}', paper_sha)
                or not isinstance(definitions, dict) or len(definitions) > 100):
            return {}
        linked = {url.removeprefix('https://arxiv.org/abs/') for url in source_urls
                  if isinstance(url, str) and url.startswith('https://arxiv.org/abs/')
                  and ARXIV.fullmatch(url.removeprefix('https://arxiv.org/abs/'))}
        if linked != {arxiv} or audit.is_symlink() or not audit.is_file():
            return {}
        with closing(readonly(audit)) as db:
            manifest = db.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()
            if manifest != [(FORMAT, renderer_sha256())]:
                return {}
            row = db.execute('''SELECT errors_json FROM title_math_scan WHERE uid=? AND kind='reading'
                AND revision=? AND source_hash=? AND title_sha256=? AND selected=1 AND fallbacks>0''',
                (uid, revision, digest(statement), digest(title))).fetchone()
        if not row:
            return {}
        errors = json.loads(row[0])
        if (not isinstance(errors, list) or len(errors) > 150
                or any(not isinstance(raw, str) or len(raw) > 10004 or raw not in title for raw in errors)):
            return {}
        source_names = set(re.findall(r'\\[A-Za-z]+', statement))
        error_names = {name for raw in errors for name in re.findall(r'\\[A-Za-z]+', raw)}
        result = {}
        for name, body in definitions.items():
            if (not isinstance(name, str) or not MACRO.fullmatch(name) or name in PRIMITIVES
                    or name not in source_names or name not in error_names
                    or not isinstance(body, str) or len(body) > 200):
                continue
            if normalize_body(body) or _static_body(body, Counter()):
                result[name] = body
        return result
    except (OSError, sqlite3.Error, TypeError, ValueError):
        return {}
