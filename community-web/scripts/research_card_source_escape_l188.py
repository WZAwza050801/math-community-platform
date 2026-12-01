"""Repair broken newline escapes only when a pinned reference confirms each formula."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from scripts.research_card_external_titles_l188 import DATASET, URL, load_upstream
from scripts.research_card_draft_scan_l188 import FORMAT as SCAN_FORMAT
from scripts.research_format_pilot_l188 import _math_spans
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

BROKEN = re.compile(r'\n(eq|ot|mid)(?![A-Za-z])')
BROKEN_V2 = re.compile(r'\n(eq|ot|mid|u)(?![A-Za-z])')
MATH_SIGNAL = re.compile(r'\\[A-Za-z]+|[_^=<>≤≥∈∉]')
FORMAT = 'l188-card-source-escape-v1'
KIND = 'l188_card_reference_escape_v1'
REPOSITORY = 'google-deepmind/formal-conjectures'
COMMIT = 'd0fda0934a9d758a213534fe0c14936c4386f777'
MIRROR_FORMAT = 'l188-card-mirror-escape-v1'
MIRROR_KIND = 'l188_card_mirror_escape_v1'
MIRROR_V2_FORMAT = 'l188-card-mirror-escape-v2'
MIRROR_V2_KIND = 'l188_card_mirror_escape_v2'
MIRROR_REPOSITORY = '0bserver07/erdos-navigator'
MIRROR_COMMIT = '6895cfc0d2e46dd990d1b234eeaf8f0f9c7e9a00'
MIRROR_BLOB = '75402c5bd3ccacb91d37a781cf830cfcf26ece2e'
MIRROR_AS_OF = '2026-02-01'


def _comparison(text: str) -> str:
    text = re.sub(r'\s+', '', text)
    return re.sub(r'\\neq(?![A-Za-z])', lambda _: r'\ne', text)


def repair_body(body: str, reference: str, number: int) -> tuple[str, list[str]]:
    if not isinstance(reference, str) or type(number) is not int or not 1 <= number <= 9999:
        raise ValueError('Invalid reference')
    if not re.search(r'# Erdős Problem ' + str(number) + r'(?![0-9])', reference):
        raise ValueError('Reference identity differs')
    docs = '\n'.join(re.findall(r'/--([\s\S]*?)-/', reference))
    reference_math = {_comparison(a or b) for a, b in
                      re.findall(r'(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$|(?<!\\)\$(?!\$)([\s\S]*?)(?<!\\)\$(?!\$)', docs)}
    return _repair(body, docs, reference_math, _comparison)


def _mirror_comparison(text: str) -> str:
    return _comparison(text).rstrip('.,;:?')


def repair_mirror_body(body: str, reference: str) -> tuple[str, list[str]]:
    if not isinstance(reference, str):
        raise ValueError('Invalid reference')
    matches = re.findall(r'\\\[([\s\S]*?)\\\]|(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$|(?<!\\)\$(?!\$)([\s\S]*?)(?<!\\)\$(?!\$)', reference)
    reference_math = {_mirror_comparison(a or b or c) for a, b, c in matches}
    return _repair(body, reference, reference_math, _mirror_comparison)


def repair_mirror_body_v2(body: str, reference: str) -> tuple[str, list[str]]:
    if not isinstance(reference, str):
        raise ValueError('Invalid reference')
    matches = re.findall(r'\\\[([\s\S]*?)\\\]|(?<!\\)\$\$([\s\S]*?)(?<!\\)\$\$|(?<!\\)\$(?!\$)([\s\S]*?)(?<!\\)\$(?!\$)', reference)
    reference_math = {_mirror_comparison(a or b or c) for a, b, c in matches}
    return _repair(body, reference, reference_math, _mirror_comparison, BROKEN_V2)


def _repair(body: str, docs: str, reference_math: set[str], comparison, broken=BROKEN) -> tuple[str, list[str]]:
    if (not isinstance(body, str) or '$$' in body or chr(96) in body or r'\(' in body or r'\[' in body
            or re.search(r'[\x00-\x09\x0b-\x1f\x7f]', body)):
        raise ValueError('Unsupported body')
    source_words = set(re.findall(r'[a-z]{4,}', body.lower()))
    reference_words = set(re.findall(r'[a-z]{4,}', docs.lower()))
    if len(source_words) < 4 or len(source_words & reference_words) / len(source_words) < 0.6:
        raise ValueError('Reference context differs')
    positions = [m.start() for m in re.finditer(r'(?<!\\)\$', body)]
    if not positions or len(positions) % 2 or len(positions) > 300:
        raise ValueError('Ambiguous math delimiters')
    errors = list(broken.finditer(body))
    if not errors or any(not any(start < m.start() < end for start, end in zip(positions[::2], positions[1::2])) for m in errors):
        raise ValueError('Broken escape outside formula')
    result, cursor, changes, outside = [], 0, [], []
    for start, end in zip(positions[::2], positions[1::2]):
        original = body[start + 1:end]
        changed = broken.sub(lambda m: '\\n' + m.group(1), original)
        if changed != original:
            if comparison(changed) not in reference_math:
                raise ValueError('Formula not found in reference')
            changes.extend('n' + m.group(1) for m in broken.finditer(original))
        trimmed = changed.strip(' ')
        if not trimmed or '\n' in trimmed or (changed != trimmed and not MATH_SIGNAL.search(trimmed)):
            raise ValueError('Unsafe math whitespace')
        outside.append(body[cursor:start])
        result.extend((body[cursor:start], '$', trimmed, '$'))
        cursor = end + 1
    outside.append(body[cursor:])
    result.append(body[cursor:])
    if re.search(r'\\[A-Za-z]+', ''.join(outside)):
        raise ValueError('Bare macro outside math')
    fixed = ''.join(result)
    _math_spans(fixed)
    return fixed, changes


def load_evidence(path: Path, expected: str) -> dict:
    raw = path.resolve(strict=True).read_bytes()
    if len(raw) > 2_000_000 or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('Reference evidence checksum differs')
    data = json.loads(raw.decode('utf-8'))
    if data.get('format') != 'l188-erdos-formal-evidence-v1' or data.get('repository') != REPOSITORY:
        raise ValueError('Invalid evidence manifest')
    files = data.get('files')
    if not isinstance(files, list) or len(files) > 100:
        raise ValueError('Invalid evidence files')
    result = {}
    for item in files:
        if (not isinstance(item, dict) or type(item.get('number')) is not int or item['number'] in result
                or not 1 <= item['number'] <= 9999 or item.get('commit') != COMMIT
                or not isinstance(item.get('content'), str) or not isinstance(item.get('blob_sha'), str)):
            raise ValueError('Invalid evidence entry')
        content = item['content'].encode('utf-8')
        blob_sha = hashlib.sha1(b'blob ' + str(len(content)).encode('ascii') + b'\0' + content).hexdigest()
        if blob_sha != item['blob_sha']:
            raise ValueError('Reference blob checksum differs')
        result[item['number']] = item
    return result


def load_mirror(path: Path, expected: str) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 40_000_000:
        raise ValueError('Invalid mirror snapshot')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('Reference evidence checksum differs')
    if hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() != MIRROR_BLOB:
        raise ValueError('Mirror snapshot Git blob differs')
    with closing(readonly(path)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('Mirror snapshot is damaged')
        dates = db.execute("SELECT as_of FROM source_provenance WHERE source='erdosproblems_site'").fetchall()
        if dates != [(MIRROR_AS_OF,)]:
            raise ValueError('Mirror source date differs')
        result = {}
        for number, content in db.execute('SELECT number,statement FROM problems'):
            if not isinstance(number, str) or not re.fullmatch(r'[1-9][0-9]{0,3}', number):
                continue
            number = int(number)
            if number in result or not isinstance(content, str) or len(content) > 100_000:
                raise ValueError('Invalid mirror statement')
            result[number] = {'content': content, 'blob_sha': MIRROR_BLOB}
    return result


def _prepare(db: sqlite3.Connection, upstream: dict, refs: dict, upstream_sha: str, evidence_sha: str,
             profile: str = 'formal') -> dict:
    if profile not in ('formal', 'mirror', 'mirror-v2'):
        raise ValueError('Invalid source profile')
    identity = renderer_sha256()
    if db.execute('SELECT format,renderer_sha256 FROM audit.scan_manifest').fetchall() != [(SCAN_FORMAT, identity)]:
        raise ValueError('Card scan or renderer changed')
    review_tables = {r[0] for r in db.execute("SELECT name FROM reviews.sqlite_master WHERE type='table'")}
    if not {'research_card_reviews', 'research_card_draft_reviews'}.issubset(review_tables):
        raise ValueError('Card review tables unavailable')
    items, skipped = [], Counter()
    rows = db.execute('''SELECT c.id,c.statement,c.source_id,c.source_dataset,c.source_url,c.label,c.paper_status,
        a.source_hash,a.kind,a.revision,a.content_hash FROM source.research_cards c JOIN audit.card_draft_scan a ON a.card_id=c.id
        WHERE c.canonical_uid IS NULL ORDER BY c.id''').fetchall()
    for uid, source, source_id, dataset, url, label, status, scan_hash, scan_kind, scan_revision, scan_content in rows:
        match = re.match(r'Erdős Problem #([0-9]+)\. ', source or '')
        pattern = BROKEN_V2 if profile == 'mirror-v2' else BROKEN
        if not match or not pattern.search(source):
            continue
        number = int(match.group(1))
        ref = refs.get(number)
        if not ref:
            skipped['reference_unavailable'] += 1
            continue
        if ((scan_kind != 'raw' and not (profile == 'mirror-v2' and scan_kind == 'draft'))
                or scan_hash != digest(source) or dataset != DATASET or url != URL
                or label != 'open_problem' or status != 'external_open'
                or not isinstance(source_id, str) or not re.fullmatch(r'UM-[1-9][0-9]*', source_id)):
            skipped['source_or_scan_mismatch'] += 1
            continue
        record = upstream.get(int(source_id[3:]))
        title, body = source[:match.end()-2], source[match.end():]
        previous = None
        if scan_kind == 'draft':
            previous = db.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance
                FROM card_editorial_history WHERE card_id=? AND revision=?''', (uid, scan_revision)).fetchone()
            try:
                prior_kind = json.loads(previous[6]).get('kind') if previous else None
            except (TypeError, ValueError, AttributeError):
                prior_kind = None
            expected_body = MARKER + '\n## ' + title + '\n\n' + body
            if (not previous or scan_revision != 1 or previous[:4] != (1, digest(source), source, title)
                    or previous[5] != 'machine' or prior_kind != 'l188_external_exact_title_v1'
                    or previous[4] not in (expected_body, expected_body + '\n') or digest(previous[4]) != scan_content):
                skipped['existing_draft_not_source_exact'] += 1
                continue
        upstream_body = record.get('statement') if isinstance(record, dict) else None
        match_kind = ('exact' if body == upstream_body else
                      'trailing_periods_removed' if isinstance(upstream_body, str) and body == upstream_body.rstrip('.') else
                      'edge_whitespace' if isinstance(upstream_body, str) and body.strip() == upstream_body.strip() else '')
        if (not record or record.get('problem_number') != 'EP-' + str(number)
                or record.get('title') != title or not match_kind):
            skipped['upstream_mismatch'] += 1
            continue
        if any(db.execute(f'SELECT 1 FROM reviews.{table} WHERE card_id=? LIMIT 1', (uid,)).fetchone()
               for table in ('research_card_reviews', 'research_card_draft_reviews')):
            skipped['human_review'] += 1
            continue
        try:
            repaired, changes = (repair_body(body, ref['content'], number) if profile == 'formal'
                                 else repair_mirror_body(body, ref['content']) if profile == 'mirror'
                                 else repair_mirror_body_v2(body, ref['content']))
        except ValueError as exc:
            skipped[str(exc)] += 1
            continue
        markdown = MARKER + '\n## ' + title + '\n\n' + repaired
        reference_sha = hashlib.sha256(ref['content'].encode('utf-8')).hexdigest()
        provenance_data = {'kind': KIND if profile == 'formal' else MIRROR_KIND if profile == 'mirror' else MIRROR_V2_KIND,
            'dataset': DATASET, 'source_id': source_id,
            'upstream_sha256': upstream_sha, 'upstream_body_match': match_kind, 'evidence_sha256': evidence_sha,
            'reference_repository': REPOSITORY if profile == 'formal' else MIRROR_REPOSITORY,
            'reference_commit': COMMIT if profile == 'formal' else MIRROR_COMMIT,
            'reference_path': f'FormalConjectures/ErdosProblems/{number}.lean' if profile == 'formal' else 'data/erdos_problems.db',
            'reference_blob_sha': ref['blob_sha'], 'reference_sha256': reference_sha,
            'changes': changes, 'math_review': 'pending'}
        if profile in ('mirror', 'mirror-v2'):
            provenance_data.update(reference_number=number, reference_snapshot_as_of=MIRROR_AS_OF)
        if profile == 'mirror-v2':
            provenance_data.update(previous_revision=scan_revision if previous else 0,
                                   previous_provenance_sha256=digest(previous[6]) if previous else '')
        provenance = json.dumps(provenance_data, sort_keys=True)
        old = db.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance
            FROM card_editorial_history WHERE card_id=? ORDER BY revision DESC LIMIT 1''', (uid,)).fetchone()
        revision = (scan_revision + 1) if previous else 1
        expected = (revision, digest(source), source, title, markdown, 'machine', provenance)
        if old and old != expected and old != previous:
            skipped['existing_draft'] += 1
            continue
        history_count = db.execute('SELECT count(*) FROM card_editorial_history WHERE card_id=?', (uid,)).fetchone()[0]
        if history_count != ((revision if old == expected else revision - 1)):
            skipped['unexpected_history'] += 1
            continue
        items.append({'uid': uid, 'source': source, 'source_hash': digest(source), 'title': title,
                      'markdown': markdown, 'provenance': provenance, 'changes': changes,
                      'reference_sha256': reference_sha, 'revision': revision, 'already': old == expected})
    safe = []
    for start in range(0, len(items), 100):
        batch = items[start:start+100]
        audits = render_many([(x['uid'], x['revision'], x['markdown']) for x in batch])
        for item in batch:
            audit = audits[item['uid']]
            if audit['fallbacks'] or audit['warning'] or audit['rendered'] != len(_math_spans(item['markdown'])):
                skipped['renderer_warning'] += 1
            else:
                safe.append(item)
    if identity != renderer_sha256():
        raise ValueError('Renderer changed')
    result_format = FORMAT if profile == 'formal' else MIRROR_FORMAT if profile == 'mirror' else MIRROR_V2_FORMAT
    return {'format': result_format, 'renderer_sha256': identity, 'upstream_sha256': upstream_sha,
            'evidence_sha256': evidence_sha, 'skipped': dict(skipped), 'items': safe}


def _report(result: dict) -> dict:
    return {key: result[key] for key in ('format', 'renderer_sha256', 'upstream_sha256', 'evidence_sha256')} | {
        'items': [{'uid': x['uid'], 'source_hash': x['source_hash'], 'draft_hash': digest(x['markdown']),
                   'reference_sha256': x['reference_sha256'], 'changes': x['changes']} for x in result['items']]}


def prepare(site: Path, editorial: Path, audit: Path, reviews: Path, upstream: Path,
            upstream_sha: str, evidence: Path, evidence_sha: str, profile: str = 'formal') -> dict:
    upstream_data = load_upstream(upstream, upstream_sha)
    refs = load_evidence(evidence, evidence_sha) if profile == 'formal' else load_mirror(evidence, evidence_sha)
    with closing(readonly(editorial)) as db:
        for name, path in (('source', site), ('audit', audit), ('reviews', reviews)):
            db.execute(f'ATTACH DATABASE ? AS {name}', (path.resolve(strict=True).as_uri() + '?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db, upstream_data, refs, upstream_sha, evidence_sha, profile)


def apply(report: dict, site: Path, editorial: Path, audit: Path, reviews: Path, metadata: Path,
          upstream: Path, evidence: Path, backup_dir: Path) -> dict:
    upstream_sha, evidence_sha = report['upstream_sha256'], report['evidence_sha256']
    if report.get('format') not in (FORMAT, MIRROR_FORMAT, MIRROR_V2_FORMAT):
        raise ValueError('Invalid report format')
    profile = {FORMAT: 'formal', MIRROR_FORMAT: 'mirror', MIRROR_V2_FORMAT: 'mirror-v2'}[report['format']]
    initial = prepare(site, editorial, audit, reviews, upstream, upstream_sha, evidence, evidence_sha, profile)
    if not initial['items'] or _report(initial) != report:
        raise ValueError('Preview changed or no candidates')
    if all(item['already'] for item in initial['items']):
        return {'inserted': 0, 'already_applied': len(initial['items'])}
    backup(site, editorial, metadata, reviews, backup_dir)
    lock = site.resolve(strict=True).with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.resolve(strict=True).as_uri() + '?mode=rw', uri=True)) as db:
            for name, path in (('source', site), ('audit', audit), ('reviews', reviews)):
                db.execute(f'ATTACH DATABASE ? AS {name}', (path.resolve(strict=True).as_uri() + '?mode=ro',))
            db.execute('BEGIN IMMEDIATE')
            refs = load_evidence(evidence, evidence_sha) if profile == 'formal' else load_mirror(evidence, evidence_sha)
            result = _prepare(db, load_upstream(upstream, upstream_sha), refs, upstream_sha, evidence_sha, profile)
            if _report(result) != report:
                raise ValueError('Inputs changed after backup')
            for item in result['items']:
                if item['already']:
                    continue
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                              VALUES(?,?,?,?,?,?, 'machine',?)''',
                           (item['uid'], item['revision'], item['source_hash'], item['source'], item['title'], item['markdown'], item['provenance']))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'inserted': sum(not x['already'] for x in result['items']),
            'already_applied': sum(x['already'] for x in result['items'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    for name in ('site', 'editorial', 'audit', 'reviews', 'upstream', 'evidence', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('upstream-sha256', 'evidence-sha256'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--metadata', type=Path)
    parser.add_argument('--backup-dir', type=Path)
    parser.add_argument('--profile', choices=('formal', 'mirror', 'mirror-v2'), default='formal')
    args = parser.parse_args()
    if args.action == 'preview':
        result = prepare(args.site, args.editorial, args.audit, args.reviews, args.upstream,
                         args.upstream_sha256, args.evidence, args.evidence_sha256, args.profile)
        fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(_report(result), stream, ensure_ascii=False, indent=2)
        print(json.dumps({'ready': sum(not x['already'] for x in result['items']),
                          'already_applied': sum(x['already'] for x in result['items']),
                          'changes': sum(len(x['changes']) for x in result['items']),
                          'skipped': result['skipped']}))
    else:
        if not args.metadata or not args.backup_dir:
            parser.error('apply requires metadata and backup-dir')
        report = json.loads(args.report.read_text(encoding='utf-8'))
        if (report.get('upstream_sha256'), report.get('evidence_sha256')) != (args.upstream_sha256, args.evidence_sha256):
            raise ValueError('Expected checksums changed')
        if report.get('format') != {'formal': FORMAT, 'mirror': MIRROR_FORMAT, 'mirror-v2': MIRROR_V2_FORMAT}[args.profile]:
            raise ValueError('Expected profile changed')
        print(json.dumps(apply(report, args.site, args.editorial, args.audit, args.reviews, args.metadata,
                               args.upstream, args.evidence, args.backup_dir)))


if __name__ == '__main__':
    main()
