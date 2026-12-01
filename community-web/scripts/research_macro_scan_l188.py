"""Read-only source-backed macro assessment for the private research archive."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from site_app.problem_editorial_l187 import expand_recorded_macros
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_source_macro_l188 import extract_definitions
from site_app.research_aux_math_l188 import renderer_sha256, has_damaging_control, has_suspected_tex_tab, has_suspected_tex_newline
from scripts.research_arxiv_source_recovery_l188 import cached_evidence

ARXIV_URL = re.compile(r'https://arxiv\.org/abs/((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?)\Z', re.I)
UNDEFINED = re.compile(r'Undefined control sequence: (\\[A-Za-z]+)')


def failed_definitions(audit: dict, definitions: dict[str, str]) -> dict[str, str]:
    names = {match.group(1) for reason in audit['reasons'] if (match := UNDEFINED.search(reason))}
    # An ambiguous \S is rejected before KaTeX reports an undefined command.
    if definitions.get(r'\S') == r'{\mathbb{S}}' and any(re.search(r'\\S(?![A-Za-z])', raw) for raw in audit['errors']):
        names.add(r'\S')
    return {name: definition for name, definition in definitions.items() if name in names}


def analyze(site: Path, editorial: Path, cache: Path, limit: int | None = None, body_audit: Path | None = None,
            require_source_manifest: bool = False) -> dict:
    cache = cache.resolve(strict=True)
    if not cache.is_dir() or (limit is not None and not 1 <= limit <= 20000):
        raise ValueError('Invalid source cache or limit')
    with closing(readonly(editorial)) as db:
        if body_audit is not None:
            db.execute('ATTACH DATABASE ? AS body_audit', (body_audit.resolve(strict=True).as_uri() + '?mode=ro',))
            manifest = db.execute('SELECT format,renderer_sha256 FROM body_audit.scan_manifest').fetchall()
            if manifest != [('research-body-math-scan-l188-v1', renderer_sha256())]:
                raise ValueError('Body audit renderer or format changed')
            db.create_function('draft_digest', 1, lambda text: digest(text or ''), deterministic=True)
            rows = db.execute('''SELECT e.uid,e.revision,e.markdown,e.source_hash,e.draft_source_hash,e.title
                FROM editorial e JOIN body_audit.body_math_scan a ON a.uid=e.uid AND a.revision=e.revision
                AND a.source_hash=e.source_hash AND a.draft_sha256=draft_digest(e.markdown)
                WHERE e.in_source=1 AND e.status='pending_review' AND (a.fallbacks>0 OR a.warning=1)
                ORDER BY e.uid''').fetchall()
        else:
            rows = db.execute('''SELECT e.uid,e.revision,e.markdown,e.source_hash,e.draft_source_hash,e.title
                FROM editorial e JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
                WHERE e.in_source=1 AND e.status='pending_review' AND (a.fallbacks>0 OR a.warning=1)
                ORDER BY e.uid''').fetchall()
    if limit is not None:
        rows = rows[:limit]
    skipped = Counter()
    prepared = {}
    with closing(readonly(site)) as db:
        db.execute('BEGIN')
        for uid, revision, markdown, source_hash, draft_hash, title in rows:
            if any(check(value) for check in (has_damaging_control, has_suspected_tex_tab, has_suspected_tex_newline)
                   for value in (title, markdown)):
                skipped['damaged_draft'] += 1
                continue
            original = db.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
            if not original or digest(original[0] or '') != source_hash or draft_hash != source_hash:
                skipped['source_mismatch'] += 1
                continue
            arxivs = {match.group(1) for (href,) in db.execute('SELECT href FROM sources WHERE problem_uid=?', (uid,))
                      if isinstance(href, str) and (match := ARXIV_URL.fullmatch(href))}
            if len(arxivs) != 1:
                skipped['paper_link_not_unique'] += 1
                continue
            arxiv = next(iter(arxivs))
            # The unversioned cache cannot prove which explicitly numbered revision it contains.
            if re.search(r'v\d+$', arxiv, flags=re.I):
                skipped['paper_version_unverified'] += 1
                continue
            filename = re.sub(r'v\d+$', '', arxiv, flags=re.I).replace('/', '_') + '.tex'
            path = cache / filename
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 20_000_000:
                skipped['paper_unavailable_or_too_large'] += 1
                continue
            try:
                raw = path.read_bytes()
                definitions = extract_definitions(raw.decode('utf-8', errors='strict'))
            except (OSError, UnicodeError):
                skipped['paper_unreadable'] += 1
                continue
            try:
                evidence = cached_evidence(path, arxiv)
            except ValueError:
                skipped['paper_evidence_invalid'] += 1
                continue
            if require_source_manifest and evidence is None:
                skipped['paper_evidence_missing'] += 1
                continue
            source_names = set(re.findall(r'\\[A-Za-z]+', original[0] or ''))
            definitions = {key: value for key, value in definitions.items() if key in source_names}
            if not definitions:
                skipped['no_unambiguous_source_macros'] += 1
                continue
            prepared[uid] = {'revision': revision, 'source_hash': source_hash, 'markdown': markdown,
                             'arxiv': arxiv, 'paper_sha256': hashlib.sha256(raw).hexdigest(),
                             'definitions': definitions, 'used': {}, 'paper_evidence': evidence}
    if not prepared:
        return {'format': 'research-macro-scan-l188-v1', 'body_audit_used': body_audit is not None, 'examined': len(rows), 'eligible': 0,
                'skipped': dict(skipped), 'candidates': []}
    original = render_many([(uid, item['revision'], item['markdown']) for uid, item in prepared.items()])
    current = {uid: item['markdown'] for uid, item in prepared.items()}
    audits = original
    for _ in range(20):
        changed = False
        for uid, item in prepared.items():
            definitions = failed_definitions(audits[uid], item['definitions'])
            if not definitions:
                continue
            revised = expand_recorded_macros(current[uid], audits[uid]['errors'], definitions)
            if revised != current[uid]:
                for raw in set(audits[uid]['errors']):
                    if current[uid].count(raw) == audits[uid]['errors'].count(raw):
                        for name, definition in definitions.items():
                            if re.search(re.escape(name) + r'(?![A-Za-z])', raw):
                                item['used'][name] = definition
                current[uid] = revised
                changed = True
        if not changed:
            break
        audits = render_many([(uid, item['revision'], current[uid]) for uid, item in prepared.items()])
    candidates = []
    for uid, item in prepared.items():
        before, after = original[uid], audits[uid]
        if (current[uid] != item['markdown'] and after['fallbacks'] < before['fallbacks']
                and after['rendered'] >= before['rendered'] and not (after['warning'] and not before['warning'])):
            candidate = {'uid': uid, 'revision': item['revision'], 'source_hash': item['source_hash'],
                               'draft_sha256': digest(item['markdown']), 'candidate_sha256': digest(current[uid]),
                               'arxiv': item['arxiv'], 'paper_sha256': item['paper_sha256'],
                               'definitions': item['used'], 'before_fallbacks': before['fallbacks'],
                               'after_fallbacks': after['fallbacks'], 'before_rendered': before['rendered'],
                               'after_rendered': after['rendered'], 'warning_after': after['warning']}
            if item['paper_evidence'] is not None:
                candidate['paper_evidence'] = item['paper_evidence']
            candidates.append(candidate)
    return {'format': 'research-macro-scan-l188-v1', 'body_audit_used': body_audit is not None, 'created_at': datetime.now(timezone.utc).isoformat(),
            'examined': len(rows), 'eligible': len(prepared), 'skipped': dict(skipped), 'candidates': candidates}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--editorial', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--limit', type=int)
    parser.add_argument('--body-audit', type=Path, required=True, help='Current renderer- and draft-bound body scan')
    parser.add_argument('--require-source-manifest', action='store_true')
    parser.add_argument('--report', type=Path, required=True, help='New private JSON file')
    args = parser.parse_args()
    # CLI reports are intended for application; historical unverified caches
    # remain available to the Python API for strictly read-only investigation.
    report = analyze(args.site, args.editorial, args.cache, args.limit, args.body_audit, True)
    fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({key: report[key] for key in ('format', 'examined', 'eligible', 'skipped')}, ensure_ascii=False))
    print('candidate_count:', len(report['candidates']))


if __name__ == '__main__':
    main()
