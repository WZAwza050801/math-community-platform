"""Read-only assessment of source-backed macro fixes for unlinked cards."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from scripts.research_macro_scan_l188 import ARXIV_URL, UNDEFINED
from site_app.problem_editorial_l187 import expand_recorded_macros
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_source_macro_l188 import extract_definitions


def analyze(site: Path, editorial: Path, audit: Path, cache: Path) -> dict:
    cache = Path(cache).resolve(strict=True)
    if not cache.is_dir():
        raise ValueError('Invalid paper cache')
    renderer = renderer_sha256()
    with closing(readonly(Path(audit))) as db:
        manifest = db.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()
        if manifest != [('research-card-math-scan-l188-v1', renderer)]:
            raise ValueError('Audit renderer or format does not match')
        rows = db.execute('''SELECT card_id,source_hash,rendered,fallbacks,warning FROM card_math_scan
                             WHERE fallbacks>0 OR warning>0 ORDER BY card_id''').fetchall()
    skipped, prepared = Counter(), {}
    with closing(readonly(Path(site))) as source, closing(readonly(Path(editorial))) as drafts:
        source.execute('BEGIN'); drafts.execute('BEGIN')
        for card_id, source_hash, rendered, fallbacks, warning in rows:
            card = source.execute('SELECT statement,source_url,canonical_uid FROM research_cards WHERE id=?', (card_id,)).fetchone()
            if not card or card[2] is not None or digest(card[0] or '') != source_hash:
                skipped['source_mismatch'] += 1
                continue
            text, url, _ = card
            if drafts.execute('SELECT 1 FROM card_editorial_history WHERE card_id=? LIMIT 1', (card_id,)).fetchone():
                skipped['existing_draft'] += 1
                continue
            if re.search(r'[\x00-\x09\x0b-\x1f\x7f]', text or ''):
                skipped['control_characters'] += 1
                continue
            match = ARXIV_URL.fullmatch(url or '')
            if not match:
                skipped['paper_link_unavailable'] += 1
                continue
            arxiv = match.group(1)
            # Cache filenames omit versions; a versioned link needs evidence of an exact match.
            if re.search(r'v\d+$', arxiv, flags=re.I):
                skipped['paper_version_unverified'] += 1
                continue
            filename = re.sub(r'v\d+$', '', arxiv, flags=re.I).replace('/', '_') + '.tex'
            paper = cache / filename
            if paper.is_symlink() or not paper.is_file() or paper.stat().st_size > 20_000_000:
                skipped['paper_unavailable_or_too_large'] += 1
                continue
            try:
                raw = paper.read_bytes()
                definitions = extract_definitions(raw.decode('utf-8', errors='strict'))
            except (OSError, UnicodeError):
                skipped['paper_unreadable'] += 1
                continue
            names = set(re.findall(r'\\[A-Za-z]+', text or ''))
            definitions = {key: value for key, value in definitions.items() if key in names}
            if not definitions:
                skipped['no_unambiguous_source_macros'] += 1
                continue
            prepared[card_id] = {'text': text, 'source_hash': source_hash, 'arxiv': arxiv,
                                 'paper_sha256': hashlib.sha256(raw).hexdigest(),
                                 'definitions': definitions, 'expected': (rendered, fallbacks, bool(warning)), 'used': {}}
    if prepared:
        initial = render_many([(uid, 0, item['text']) for uid, item in prepared.items()])
        for uid in list(prepared):
            a = initial[uid]
            if (a['rendered'], a['fallbacks'], bool(a['warning'])) != prepared[uid]['expected']:
                skipped['audit_mismatch'] += 1
                del prepared[uid]
        current = {uid: item['text'] for uid, item in prepared.items()}
        audits = {uid: initial[uid] for uid in prepared}
        for _ in range(20):
            changed = False
            for uid, item in prepared.items():
                undefined = {m.group(1) for reason in audits[uid]['reasons'] if (m := UNDEFINED.search(reason))}
                definitions = {name: value for name, value in item['definitions'].items() if name in undefined}
                revised = expand_recorded_macros(current[uid], audits[uid]['errors'], definitions)
                if revised != current[uid]:
                    for name, definition in definitions.items():
                        if any(re.search(re.escape(name) + r'(?![A-Za-z])', raw) for raw in audits[uid]['errors']):
                            item['used'][name] = definition
                    current[uid] = revised
                    changed = True
            if not changed:
                break
            audits = render_many([(uid, 0, current[uid]) for uid in prepared])
    else:
        initial, current, audits = {}, {}, {}
    candidates = []
    for uid, item in prepared.items():
        before, after = initial[uid], audits[uid]
        if any(re.search(re.escape(name) + r'(?![A-Za-z])', formula)
               for formula in after['observed_formulas'] for name in item['definitions']):
            skipped['unexpanded_source_macro'] += 1
            continue
        if (current[uid] == item['text'] or after['fallbacks'] or after['warning']
                or after['rendered'] < before['rendered'] or not item['used']):
            skipped['not_fully_resolved'] += 1
            continue
        candidates.append({'card_id': uid, 'source_hash': item['source_hash'], 'arxiv': item['arxiv'],
                           'paper_sha256': item['paper_sha256'], 'definitions': item['used'],
                           'candidate_sha256': digest(current[uid]), 'before_fallbacks': before['fallbacks'],
                           'after_fallbacks': after['fallbacks'], 'before_rendered': before['rendered'],
                           'after_rendered': after['rendered']})
    if renderer != renderer_sha256():
        raise ValueError('Renderer changed during assessment')
    return {'format': 'research-card-source-macro-scan-l188-v1', 'created_at': datetime.now(timezone.utc).isoformat(),
            'renderer_sha256': renderer, 'examined': len(rows), 'skipped': dict(skipped), 'candidates': candidates}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('site', 'editorial', 'audit', 'cache', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    report = analyze(args.site, args.editorial, args.audit, args.cache)
    fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({'examined': report['examined'], 'skipped': report['skipped'],
                      'candidate_count': len(report['candidates'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
