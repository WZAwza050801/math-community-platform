"""Repair a narrowly identified machine-draft TeX escape, with reproducible checks."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import has_suspicious_control, renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT = 'research-text-escape-l188-v1'
KIND = 'l188_machine_text_escape_repair'
BROKEN, FIXED, MARK = '\text{', r'\text{', 'L188PROBETOKEN'
ALLOWED = {'machine_rewrite', 'machine_draft', 'json_escape_recovery', 'inline_double_escape_l187'}
COMBINED_FORMAT = 'research-control-escape-l188-v1'
COMBINED_KIND = 'l188_machine_control_escape_repair'
ARROW_FORMAT = 'research-arrow-escape-l188-v1'
ARROW_KIND = 'l188_machine_arrow_escape_repair'
NEWLINE_FORMAT = 'research-newline-escape-l188-v1'
NEWLINE_KIND = 'l188_machine_newline_escape_repair'
COMBINED_RULES = {
    '\text{': r'\text{', '\x0crac{': r'\frac{', '\x0crak{': r'\frak{',
    '\x08oldsymbol{': r'\boldsymbol{', '\x08ar{': r'\bar{',
    '\x08igcap': r'\bigcap', '\x08igotimes': r'\bigotimes',
    '\x08igl': r'\bigl', '\x08igr': r'\bigr',
}
COMBINED_PATTERN = re.compile('|'.join(re.escape(value) + (r'(?![A-Za-z])' if value[-1].isalpha() else '')
                                       for value in sorted(COMBINED_RULES, key=len, reverse=True)))
ARROW_RULES = {**COMBINED_RULES, '\to': r'\to'}
ARROW_PATTERN = re.compile('|'.join(re.escape(value) + (r'(?![A-Za-z])' if value[-1].isalpha() else '')
                                    for value in sorted(ARROW_RULES, key=len, reverse=True)))
BROKEN_ARROW = re.compile(r'\to(?![A-Za-z])')
SOURCE_ARROW = re.compile(r'->|\u2192|\\to(?![A-Za-z])')
NEWLINE_RULES = {'\nabla': r'\nabla', '\nu': r'\nu'}
NEWLINE_PATTERN = re.compile(r'\n(?:abla|u)(?![A-Za-z])')
FORMAT_COMMANDS = re.compile(r'\\(?:text|mathrm|mathbf|mathbb|mathcal|boldsymbol|bar|overline)(?![A-Za-z])')
GREEK_NAMES = str.maketrans({'α':'alpha', 'β':'beta', 'γ':'gamma', 'δ':'delta', 'ε':'epsilon',
    'θ':'theta', 'λ':'lambda', 'μ':'mu', 'ν':'nu', 'π':'pi', 'ρ':'rho', 'σ':'sigma', 'φ':'phi', 'χ':'chi', 'ω':'omega'})


def _near_arrow(text: str, start: int, end: int) -> tuple[str, str] | None:
    def tokens(value: str) -> list[str]:
        value = FORMAT_COMMANDS.sub('', value)
        value = unicodedata.normalize('NFKC', value).translate(GREEK_NAMES)
        value = value.replace('{', '').replace('}', '').replace('\\', '')
        return re.findall(r'[^\W_]+(?:_[^\W_]+)*', value, flags=re.UNICODE)
    left, right = tokens(text[max(0, start-120):start]), tokens(text[end:end+120])
    return (left[-1], right[0]) if left and right else None


def source_supports_arrows(source: str, text: str) -> bool:
    draft_arrows = list(BROKEN_ARROW.finditer(text))
    if not draft_arrows:
        return False
    source_pairs = Counter(_near_arrow(source, match.start(), match.end()) for match in SOURCE_ARROW.finditer(source))
    draft_pairs = Counter(_near_arrow(text, match.start(), match.end()) for match in draft_arrows)
    return None not in draft_pairs and all(source_pairs[pair] >= count for pair, count in draft_pairs.items())


def _symbol_context(text: str, start: int, end: int) -> tuple[str, str, str] | None:
    stop = {'a', 'an', 'the', 'and', 'or', 'of', 'to', 'for', 'in', 'on', 'is', 'be', 'as', 'with'}
    def tokens(value: str) -> list[str]:
        value = FORMAT_COMMANDS.sub('', value)
        value = unicodedata.normalize('NFKC', value).translate(GREEK_NAMES).replace('\\', '').lower()
        values = re.findall(r'[^\W_]+(?:_[^\W_]+)*', value, flags=re.UNICODE)
        return [('depend' if x in ('depends', 'depending') else x) for x in values if x not in stop]
    left, right = tokens(text[max(0, start-120):start]), tokens(text[end:end+120])
    return (left[-1], right[0], right[1]) if left and len(right) >= 2 else None


def source_supports_newlines(source: str, text: str) -> bool:
    """Require each suspect command's neighboring atoms in the original source."""
    broken = list(NEWLINE_PATTERN.finditer(text))
    if not broken:
        return False
    sources = {
        '\nu': re.compile(r'ν|\\nu(?![A-Za-z])|\bnu\b'),
        '\nabla': re.compile(r'∇|\\nabla(?![A-Za-z])|\bnabla\b'),
    }
    for damaged, pattern in sources.items():
        draft_contexts = Counter(_symbol_context(text, m.start(), m.end()) for m in broken if m.group() == damaged)
        source_contexts = Counter(_symbol_context(source, m.start(), m.end()) for m in pattern.finditer(source))
        if None in draft_contexts or any(source_contexts[ctx] != 1 or count != 1 for ctx, count in draft_contexts.items()):
            return False
    return True


def occurrences(text: str, profile: str) -> int:
    if profile == 'newline':
        return len(NEWLINE_PATTERN.findall(text))
    if profile == 'arrow':
        return len(ARROW_PATTERN.findall(text))
    return len(COMBINED_PATTERN.findall(text)) if profile == 'combined' else text.count(BROKEN)


def proposal(uid: str, revision: int, text: str, title: str, profile: str = 'text') -> tuple[str, dict] | None:
    """Only restore tab+'ext{' when every occurrence parses inside a formula."""
    if not text or MARK in text or MARK in title or has_suspicious_control(title):
        return None
    if profile not in ('text', 'combined', 'arrow', 'newline'):
        raise ValueError('Unknown escape repair profile')
    count = occurrences(text, profile)
    if not count or count > 100:
        return None
    pattern, rules = ((NEWLINE_PATTERN, NEWLINE_RULES) if profile == 'newline' else
                      (ARROW_PATTERN, ARROW_RULES) if profile == 'arrow' else (COMBINED_PATTERN, COMBINED_RULES))
    repaired = pattern.sub(lambda match: rules[match.group()], text) if profile in ('combined', 'arrow', 'newline') else text.replace(BROKEN, FIXED)
    if has_suspicious_control(repaired):
        return None
    if profile in ('combined', 'arrow', 'newline'):
        counter = iter(range(1, count + 1))
        probe = pattern.sub(lambda match: MARK + str(next(counter)) + 'Q' + rules[match.group()], text)
    else:
        probe = text
        for i in range(1, count + 1):
            probe = probe.replace(BROKEN, FIXED + MARK + str(i) + 'Q', 1)
    audits = render_many([(uid + ':before', revision, text), (uid + ':after', revision, repaired),
                          (uid + ':probe', revision, probe)])
    before, after, observed = audits[uid + ':before'], audits[uid + ':after'], audits[uid + ':probe']
    tokens = '\n'.join(observed['observed_formulas'])
    if (any(tokens.count(MARK + str(i) + 'Q') != 1 for i in range(1, count + 1))
            or after['fallbacks'] or after['warning'] or after['rendered'] < before['rendered']):
        return None
    return repaired, after


def _kind(raw: str) -> str | None:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return value.get('kind') if isinstance(value, dict) else None


def _machine_history(db: sqlite3.Connection, uid: str, revision: int) -> bool:
    rows = db.execute('SELECT status,provenance FROM editorial_history WHERE uid=? AND revision<=?', (uid, revision)).fetchall()
    allowed = ALLOWED | {KIND, COMBINED_KIND, ARROW_KIND, NEWLINE_KIND}
    return bool(rows) and all(status == 'pending_review' and _kind(raw) in allowed for status, raw in rows)


def _reject_human_reviews(db: sqlite3.Connection, rows: list[dict], schema: str = 'main') -> None:
    for row in rows:
        if not row['already'] and db.execute(
                f'SELECT 1 FROM {schema}.research_reviews WHERE uid=? LIMIT 1', (row['uid'],)).fetchone():
            raise ValueError('Human review exists: ' + row['uid'])


def analyze(site: Path, editorial: Path, profile: str = 'text', *, reviews: Path) -> dict:
    if profile not in ('text', 'combined', 'arrow', 'newline'):
        raise ValueError('Unknown escape repair profile')
    identity = renderer_sha256()
    candidates = []
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db, closing(readonly(reviews)) as review_db:
        source.execute('BEGIN')
        db.execute('BEGIN')
        review_db.execute('BEGIN')
        condition = ("(instr(markdown,char(10)||'u')>0 OR instr(markdown,char(10)||'abla')>0)" if profile == 'newline' else
                     "instr(markdown,char(9)||'o')>0" if profile == 'arrow' else
                     "(instr(markdown,char(9))>0 OR instr(markdown,char(8))>0 OR instr(markdown,char(12))>0)" if profile == 'combined' else
                     "instr(markdown,char(9)||'ext{')>0")
        rows = db.execute('''SELECT uid,revision,source_hash,draft_source_hash,title,markdown,provenance
            FROM editorial WHERE in_source=1 AND status='pending_review' AND ''' + condition + ' ORDER BY uid').fetchall()
        for uid, rev, source_hash, draft_hash, title, text, provenance in rows:
            original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
            history = db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?', (uid, rev)).fetchone()
            allowed = ALLOWED | ({KIND, COMBINED_KIND, ARROW_KIND} if profile == 'newline' else {KIND, COMBINED_KIND} if profile == 'arrow' else {KIND} if profile == 'combined' else set())
            if (_kind(provenance) not in allowed or not original or source_hash != digest(original[0] or '')
                    or draft_hash != source_hash or not history or history != (source_hash, title, text, 'pending_review', provenance)
                    or not _machine_history(db, uid, rev)
                    or review_db.execute('SELECT 1 FROM research_reviews WHERE uid=? LIMIT 1', (uid,)).fetchone()
                    or (profile == 'arrow' and not source_supports_arrows(original[0] or '', text))
                    or (profile == 'newline' and not source_supports_newlines(original[0] or '', text))):
                continue
            result = proposal(uid, rev, text, title, profile)
            if result:
                repaired, _ = result
                candidates.append({'uid': uid, 'revision': rev, 'source_hash': source_hash,
                    'draft_sha256': digest(text), 'title_sha256': digest(title),
                    'provenance_sha256': digest(provenance), 'candidate_sha256': digest(repaired),
                    'occurrences': occurrences(text, profile)})
    if identity != renderer_sha256():
        raise ValueError('Renderer changed during preview')
    return {'format': NEWLINE_FORMAT if profile == 'newline' else ARROW_FORMAT if profile == 'arrow' else COMBINED_FORMAT if profile == 'combined' else FORMAT,
            'renderer_sha256': identity, 'examined': len(rows), 'candidates': candidates}


def _prepare(report: dict, source: sqlite3.Connection, db: sqlite3.Connection) -> list[dict]:
    if (not isinstance(report, dict) or report.get('format') not in (FORMAT, COMBINED_FORMAT, ARROW_FORMAT, NEWLINE_FORMAT) or report.get('renderer_sha256') != renderer_sha256()
            or not isinstance(report.get('candidates'), list) or len(report['candidates']) > 200):
        raise ValueError('Invalid or stale report')
    profile = 'newline' if report['format'] == NEWLINE_FORMAT else 'arrow' if report['format'] == ARROW_FORMAT else 'combined' if report['format'] == COMBINED_FORMAT else 'text'
    allowed = ALLOWED | ({KIND, COMBINED_KIND, ARROW_KIND} if profile == 'newline' else {KIND, COMBINED_KIND} if profile == 'arrow' else {KIND} if profile == 'combined' else set())
    prepared, seen = [], set()
    for item in report['candidates']:
        if not isinstance(item, dict):
            raise ValueError('Invalid item')
        uid, rev = item.get('uid'), item.get('revision')
        if not isinstance(uid, str) or not uid or uid in seen or not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
            raise ValueError('Invalid item identity')
        seen.add(uid)
        original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
        old = db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?', (uid, rev)).fetchone()
        current = db.execute('''SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance
                                FROM editorial WHERE uid=?''', (uid,)).fetchone()
        if (not original or not old or not current or not current[6] or old[3] != 'pending_review'
                or old[0] != item.get('source_hash') or old[0] != digest(original[0] or '')
                or current[1] != old[0] or current[2] != old[0] or current[5] != 'pending_review'
                or _kind(old[4]) not in allowed or not _machine_history(db, uid, rev) or digest(old[1]) != item.get('title_sha256')
                or digest(old[2]) != item.get('draft_sha256') or digest(old[4]) != item.get('provenance_sha256')
                or occurrences(old[2], profile) != item.get('occurrences')
                or (profile == 'arrow' and not source_supports_arrows(original[0] or '', old[2]))
                or (profile == 'newline' and not source_supports_newlines(original[0] or '', old[2]))):
            raise ValueError('Source, history or status changed: ' + uid)
        result = proposal(uid, rev, old[2], old[1], profile)
        if not result or digest(result[0]) != item.get('candidate_sha256'):
            raise ValueError('Candidate no longer safe: ' + uid)
        repaired, audit = result
        provenance = json.dumps({'kind': NEWLINE_KIND if profile == 'newline' else ARROW_KIND if profile == 'arrow' else COMBINED_KIND if profile == 'combined' else KIND,
                                 'previous_revision': rev, 'math_review': 'pending',
                                 'operation': 'restore_source_matched_newline_commands' if profile == 'newline' else 'restore_arrow_and_known_control_escapes' if profile == 'arrow' else 'restore_known_control_escapes' if profile == 'combined' else 'restore_tab_text_command'}, sort_keys=True)
        if current == (rev, old[0], old[0], old[1], old[2], 'pending_review', 1, old[4]):
            already = False
        elif current == (rev + 1, old[0], old[0], old[1], repaired, 'pending_review', 1, provenance):
            already = True
        else:
            raise ValueError('Current draft changed: ' + uid)
        prepared.append({'uid': uid, 'revision': rev, 'source_hash': old[0], 'title': old[1],
                         'markdown': repaired, 'provenance': provenance, 'audit': audit, 'already': already})
    return prepared


def preview(report: dict, site: Path, editorial: Path, reviews: Path) -> dict:
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db:
        source.execute('BEGIN'); db.execute('BEGIN')
        rows = _prepare(report, source, db)
    with closing(readonly(reviews)) as review_db:
        _reject_human_reviews(review_db, rows)
    return {'ready': sum(not r['already'] for r in rows), 'already_applied': sum(r['already'] for r in rows)}


def apply(report: dict, site: Path, editorial: Path, metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    preview(report, site, editorial, reviews)
    backup(site, editorial, metadata, reviews, backup_dir)
    if site.is_symlink() or editorial.is_symlink() or site.resolve(strict=True) == editorial.resolve(strict=True):
        raise ValueError('Invalid paths')
    lock = site.resolve().with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(readonly(site)) as source, closing(sqlite3.connect(editorial.resolve(strict=True).as_uri() + '?mode=rw', uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS reviews', (reviews.resolve(strict=True).as_uri() + '?mode=ro',))
            source.execute('BEGIN'); db.execute('BEGIN IMMEDIATE')
            rows = _prepare(report, source, db)
            _reject_human_reviews(db, rows, 'reviews')
            for row in rows:
                if row['already']:
                    continue
                uid, oldrev, rev = row['uid'], row['revision'], row['revision'] + 1
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?',
                           (row['markdown'], rev, row['provenance'], uid))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",
                           (uid, rev, row['source_hash'], row['title'], row['markdown'], row['provenance']))
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                           (uid, rev, row['audit']['rendered'], 0, 0))
                previous = db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'", (uid, oldrev)).fetchall()
                for model, notes, when in previous:
                    inherited = f'沿用第 {oldrev} 版的机器疑点（{when}）；新稿未重新核对，需继续核查。\n{notes}'
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                                  VALUES(?,?,?,?,?,?,?)''', (uid, rev, row['source_hash'], 'l188-carried:' + model,
                                  'needs_revision', inherited, json.dumps({'kind': 'carried_forward', 'original_revision': oldrev})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': sum(not r['already'] for r in rows), 'already_applied': sum(r['already'] for r in rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['analyze', 'preview', 'apply'])
    parser.add_argument('--profile', choices=['text', 'combined', 'arrow', 'newline'], default='text')
    for name in ('site', 'editorial'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('report', 'metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.action == 'analyze':
        if not args.reviews:
            parser.error('analyze requires --reviews')
        result = analyze(args.site, args.editorial, args.profile, reviews=args.reviews)
        if not args.report:
            parser.error('analyze requires a new --report path')
        with args.report.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
    else:
        if not args.report:
            parser.error('preview/apply requires --report')
        if not args.reviews:
            parser.error('preview/apply requires --reviews')
        with args.report.open(encoding='utf-8') as stream:
            report = json.load(stream)
        if args.action == 'apply':
            if not all((args.metadata, args.reviews, args.backup_dir)):
                parser.error('apply requires --metadata, --reviews and --backup-dir')
            result = apply(report, args.site, args.editorial, args.metadata, args.reviews, args.backup_dir)
        else:
            result = preview(report, args.site, args.editorial, args.reviews)
    print(json.dumps(result if args.action != 'analyze' else {'examined': result['examined'], 'eligible': len(result['candidates'])}))


if __name__ == '__main__':
    main()
