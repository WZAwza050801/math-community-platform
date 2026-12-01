"""Safely prepare source-bound drafts for narrowly identified spaced math."""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
from collections import Counter
from contextlib import closing
from pathlib import Path

from scripts.research_card_external_titles_l188 import DATASET, URL, apply as apply_batch, load_upstream, report_for
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256

FORMAT = 'l188_external_spaced_math_batch_v1'
KIND = 'l188_external_spaced_math_v1'
NOTATION_FORMAT = 'l188_external_spaced_notation_batch_v1'
NOTATION_KIND = 'l188_external_spaced_notation_v1'
SPACED = re.compile(r'(?<!\\)(?<!\$)\$(?!\$)[ \t]+\\[A-Za-z]')
SPACED_ANY = re.compile(r'(?<!\\)(?<!\$)\$(?!\$)[ \t]+(?=\S)|(?<=\S)[ \t]+(?<!\\)\$(?!\$)')
MATH_SIGNAL = re.compile(r'\\[A-Za-z]+|[_^=<>≤≥∈∉]')


def _escaped(text: str, pos: int) -> bool:
    count = 0
    while pos and text[pos - 1] == '\\':
        count += 1
        pos -= 1
    return count % 2 == 1


def normalize(text: str, profile: str = 'commands') -> tuple[str, list[str], list[dict]]:
    if profile not in ('commands','notation'):
        raise ValueError('Unknown spaced math profile')
    if '$$' in text or '`' in text or r'\(' in text or r'\[' in text:
        raise ValueError('Mixed or code delimiters require manual review')
    if re.search(r'[\x00-\x09\x0b-\x1f\x7f]', text):
        raise ValueError('Control characters require manual review')
    positions = [i for i, char in enumerate(text) if char == '$' and not _escaped(text, i)]
    if len(positions) % 2 or len(positions) > 300:
        raise ValueError('Dollar delimiters are unbalanced or too numerous')
    result, outside, formulas, edits = [], [], [], []
    cursor = 0
    for start, end in zip(positions[::2], positions[1::2]):
        content = text[start + 1:end]
        trimmed = content.strip(' ')
        safe_start = bool(re.match(r'\\[A-Za-z]',trimmed))
        if profile == 'notation' and MATH_SIGNAL.search(trimmed):
            safe_start = True
        if not trimmed or '\n' in trimmed or (content != trimmed and not safe_start):
            raise ValueError('Ambiguous spaced math delimiter')
        leading = len(content) - len(content.lstrip(' '))
        trailing = len(content) - len(content.rstrip(' '))
        if leading or trailing:
            edits.append({'start': start + 1, 'end': end, 'leading': leading, 'trailing': trailing})
        outside.append(text[cursor:start])
        result.extend((text[cursor:start], '$', trimmed, '$'))
        formulas.append(trimmed)
        cursor = end + 1
    outside.append(text[cursor:])
    result.append(text[cursor:])
    if not edits or re.search(r'\\[A-Za-z]+', ''.join(outside)):
        raise ValueError('No safe change or unrecognized macro outside math')
    return ''.join(result), formulas, edits


def plan(site: Path, editorial: Path, audit: Path, upstream: Path, upstream_sha: str, profile: str = 'commands') -> dict:
    if profile not in ('commands','notation'):
        raise ValueError('Unknown spaced math profile')
    source_by_id = load_upstream(upstream, upstream_sha)
    renderer = renderer_sha256()
    with closing(readonly(audit)) as db:
        if db.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall() != [('research-card-math-scan-l188-v1', renderer)]:
            raise ValueError('Audit renderer or format does not match')
        audit_hashes = dict(db.execute('SELECT card_id,source_hash FROM card_math_scan'))
    skipped, provisional = Counter(), []
    with closing(readonly(site)) as source, closing(readonly(editorial)) as drafts:
        source.execute('BEGIN'); drafts.execute('BEGIN')
        rows = source.execute('''SELECT id,statement,source_url,source_id,label,paper_status
            FROM research_cards WHERE canonical_uid IS NULL AND source_dataset=? ORDER BY id''', (DATASET,)).fetchall()
        selector = SPACED_ANY if profile == 'notation' else SPACED
        rows = [row for row in rows if isinstance(row[1], str) and selector.search(row[1])]
        for uid, text, url, source_id, label, status in rows:
            if not isinstance(source_id, str) or not re.fullmatch(r'UM-[1-9][0-9]*', source_id):
                skipped['invalid_source'] += 1; continue
            if url != URL or label != 'open_problem' or status != 'external_open':
                skipped['source_metadata_mismatch'] += 1; continue
            if audit_hashes.get(uid) != digest(text):
                skipped['source_mismatch'] += 1; continue
            record = source_by_id.get(int(source_id[3:]))
            if not record or not isinstance(record.get('title'), str) or not isinstance(record.get('statement'), str):
                skipped['upstream_missing'] += 1; continue
            title, upstream_body = record['title'], record['statement']
            if not title.strip() or len(title) > 180 or '\n' in title or '\r' in title or not text.startswith(title + '. '):
                skipped['upstream_title_mismatch'] += 1; continue
            body = text[len(title) + 2:]
            if (not body or re.search(r'(?m)^#{2,3} ', body) or not
                    (body == upstream_body or body == upstream_body.rstrip('.') or body.strip() == upstream_body.strip())):
                skipped['upstream_body_mismatch'] += 1; continue
            try:
                normalized, formulas, edits = normalize(text,profile)
            except ValueError:
                skipped['ambiguous_delimiters'] += 1; continue
            if not normalized.startswith(title + '. '):
                skipped['title_changed'] += 1; continue
            revised_body = normalized[len(title) + 2:]
            markdown = MARKER + '\n## ' + title + '\n\n' + revised_body + '\n'
            provenance = json.dumps({'kind': NOTATION_KIND if profile == 'notation' else KIND, 'dataset': DATASET, 'source_id': source_id,
                'upstream_sha256': upstream_sha, 'edits': edits}, sort_keys=True)
            previous = drafts.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance
                FROM card_editorial_history WHERE card_id=? ORDER BY revision DESC LIMIT 1''', (uid,)).fetchone()
            already = bool(previous and previous == (1, digest(text), text, title, markdown, 'machine', provenance))
            if previous and not already:
                skipped['existing_draft'] += 1; continue
            provisional.append({'card_id': uid, 'source': text, 'source_hash': digest(text), 'title': title,
                'markdown': markdown, 'draft_sha256': digest(markdown), 'provenance': provenance,
                'already': already, 'normalized': normalized, 'formulas': formulas, 'edits': edits})
    candidates = []
    for start in range(0, len(provisional), 200):
        batch = provisional[start:start + 200]
        normalized_audits = render_many([(x['card_id'], 0, x['normalized']) for x in batch])
        draft_audits = render_many([(x['card_id'], 0, x['markdown']) for x in batch])
        for item in batch:
            a, b = normalized_audits[item['card_id']], draft_audits[item['card_id']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning']
                    or a['observed_formulas'] != item['formulas'] or b['observed_formulas'] != item['formulas']
                    or a['rendered'] != len(item['formulas']) or b['rendered'] != len(item['formulas'])):
                skipped['render_unresolved'] += 1; continue
            candidates.append(item)
    if renderer != renderer_sha256():
        raise ValueError('Renderer changed during planning')
    return {'format': NOTATION_FORMAT if profile == 'notation' else FORMAT, 'renderer_sha256': renderer, 'upstream_sha256': upstream_sha,
            'examined': len(rows), 'skipped': dict(skipped), 'candidates': candidates}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    parser.add_argument('--profile', choices=('commands','notation'), default='commands')
    for name in ('site', 'editorial', 'audit', 'upstream', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--upstream-sha256', required=True)
    for name in ('metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.action == 'preview':
        result = plan(args.site, args.editorial, args.audit, args.upstream, args.upstream_sha256,args.profile)
        fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report_for(result), stream, ensure_ascii=False, indent=2)
        print(json.dumps({'examined': result['examined'], 'skipped': result['skipped'],
                          'ready': sum(not item['already'] for item in result['candidates']),
                          'already_applied': sum(item['already'] for item in result['candidates'])}))
    else:
        if not all((args.metadata, args.reviews, args.backup_dir)):
            parser.error('apply requires metadata, reviews and backup-dir')
        report = json.loads(args.report.read_text(encoding='utf-8'))
        if report.get('upstream_sha256') != args.upstream_sha256:
            raise ValueError('Upstream checksum differs from report')
        if report.get('format') != (NOTATION_FORMAT if args.profile == 'notation' else FORMAT):
            raise ValueError('Profile differs from report')
        print(json.dumps(apply_batch(report, args.site, args.editorial, args.audit, args.upstream,
                                     args.metadata, args.reviews, args.backup_dir, planner=functools.partial(plan,profile=args.profile))))


if __name__ == '__main__':
    main()
