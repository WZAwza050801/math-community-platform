"""Build or export a catalog inventory from standalone SQLite snapshots."""

import argparse
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from site_app.inventory_history import compare_history
from site_app.research_inventory import (
    FINDING_HEADERS, SOURCE_HEADERS, csv_rows, normalize_valid_until, open_report, publish,
    read_report, record_failure, select_findings, select_sources,
)
from site_app.trial_catalog_topics import TOPIC_ASSIGNMENTS


FORMAT = 1
REQUIRED = ('source', 'archive', 'trial')
OPTIONAL = ('editorial', 'reviews')
GENERIC = {'open_problem', 'problem', 'conjecture', 'unknown', 'unclassified', 'unspecified', 'other', 'pending'}
RECORD_TYPES = {
    'question': 'problem', 'research_problem': 'problem', 'real_open': 'problem',
    'open_at_paper_time': 'problem', 'problem_card': 'problem',
    'theorem': 'theorem', 'solved_in_paper': 'theorem', 'result': 'theorem',
    'background': 'background', 'background_open': 'background', 'background_known_open': 'background',
    'source_index': 'index', 'dataset_index': 'index', 'index_card': 'index', 'index': 'index',
    'future_application': 'commentary', 'method_obstruction': 'commentary', 'not_a_proposition': 'commentary',
}
KIND_LABELS = {'problem': '问题', 'theorem': '定理或结果', 'background': '背景条目',
               'index': '来源索引卡', 'commentary': '评论或展望', 'unknown': '类型未知'}
ISSUES = {
    'unlinked': '未归并题卡', 'broken_link': '归并目标缺失', 'broken_rep': '代表题卡缺失或归属不一致',
    'retired_link': '题卡仍指向已归并的旧题号',
    'same_source_id': '同来源编号重复', 'same_text': '相同题面候选', 'cross_source_title': '跨来源同标题候选',
    'missing_label': '缺原始标签', 'generic_label': '通用标签', 'missing_msc': '题卡缺主 MSC',
    'invalid_msc': '需核对 MSC', 'canonical_msc_from_rep': '规范题可由代表卡补主 MSC',
    'canonical_missing_msc': '规范题缺主 MSC', 'missing_statement': '缺题面', 'missing_locator': '缺原文定位',
    'missing_source': '缺来源标识', 'missing_license': '缺许可信息', 'missing_paper': '论文关联未解析',
    'missing_doi': '论文缺 DOI', 'missing_year': '论文缺发表年', 'missing_journal': '论文缺期刊',
    'status_without_evidence': '状态缺已关联事件',
    'source_not_in_archive': '源库规范题未在档案快照找到', 'archive_not_in_source': '档案题未在源库快照找到',
    'archive_not_in_trial': '档案题未进内测快照', 'restricted': '档案题受限',
    'trial_not_in_archive': '内测题未在档案快照找到', 'restricted_in_trial': '受限题出现在内测快照',
    'history_overlap': '历史差异交集', 'history_risk_overlap': '首批风险交集',
}

HISTORY_METRICS = {
    'history_current': ('当前批题目录', '当前批 CSV 的完整规范题号'),
    'history_differences': ('历史旧稿差异', '历史差异 CSV 的完整规范题号'),
    'history_overlap': ('本批历史交集', '当前批与历史差异 CSV 的规范题号交集'),
    'history_risk': ('首批风险', '可选首批风险 CSV 的完整规范题号'),
    'history_risk_overlap': ('本批风险交集', '当前批与首批风险 CSV 的规范题号交集'),
}


def first(row, *fields):
    for field in fields:
        value = row.get(field)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ''


def display(value, limit=180):
    return ' '.join(str(value).split())[:limit]


def safe_source_url(value):
    try:
        url = urlsplit(value)
        if url.scheme in ('http', 'https') and url.hostname and not url.username and not url.password:
            return urlunsplit((url.scheme, url.netloc, url.path, '', ''))
    except ValueError:
        pass
    return ''


def columns(db, table):
    return {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}


def records(db, table, fields):
    names = [field for field in fields.split() if field in columns(db, table)]
    if not names:
        return iter(())
    sql = ','.join(f'"{name}"' for name in names)
    return (dict(row) for row in db.execute(f'SELECT {sql} FROM "{table}"'))


def keyed(rows, *fields):
    result = {}
    for row in rows:
        key = first(row, *fields)
        if key:
            if key in result:
                raise ValueError(f'Duplicate identifier in {fields[0]}')
            result[key] = row
    return result


def _uids(db, table, column):
    if column not in columns(db, table):
        raise ValueError(f'Missing {table}.{column}')
    return set(keyed(records(db, table, column), column))


def _optional_uids(db, table, column):
    if not db or column not in columns(db, table):
        return None
    return {first(row, column) for row in records(db, table, column)} - {''}


def _snapshot_state(path):
    wal = path.with_name(path.name + '-wal')
    if wal.exists() and wal.stat().st_size:
        raise ValueError('Input has uncheckpointed WAL; use a standalone backup')
    stat = path.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def _snapshot(stack, path):
    state = _snapshot_state(path)
    connection = stack.enter_context(closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)))
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA query_only=ON')
    connection.execute('PRAGMA trusted_schema=OFF')
    if connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
        raise ValueError('Input snapshot failed quick_check')
    with path.open('rb') as handle:
        checksum = hashlib.file_digest(handle, 'sha256').hexdigest()
    return connection, checksum, state


def inspect(dbs):
    source, archive, trial = (dbs[key] for key in REQUIRED)
    field = columns(source, 'problems')
    if 'id' not in field:
        raise ValueError('Source snapshot lacks problems.id')
    metrics, findings = {}, []

    def metric(key, title, count, denominator=None, basis=''):
        metrics[key] = dict(title=title, count=count, denominator=denominator, basis=basis)

    def flag(code, entity, uid, source_id='', msc='', kind='unknown', detail=''):
        findings.append((code, entity, display(uid), display(source_id), display(msc, 12), kind,
                         detail or ISSUES[code]))

    canonical_available = 'canonical_uid' in columns(source, 'canonical_problem')
    canonical_all = keyed(records(source, 'canonical_problem',
                              'canonical_uid rep_card_id msc_primary status review_state merged_into'), 'canonical_uid')
    retired = {uid for uid, row in canonical_all.items() if first(row, 'merged_into')}
    canonical = {uid: row for uid, row in canonical_all.items() if uid not in retired}
    msc_codes = {first(row, 'code').upper() for row in records(source, 'msc_code', 'code')}
    msc_format = re.compile(r'[0-9]{2}(?:[A-Z](?:[0-9]{2})?|-[0-9]{2})?\Z')

    def bad_msc(code):
        return not msc_format.fullmatch(code) or bool(msc_codes and len(code) == 5 and code not in msc_codes)

    source_table = next((t for t in ('source_datasets', 'source_registry') if columns(source, t)), None)
    registry = keyed(records(source, source_table,
        'id dataset_id source_dataset_id source_dataset source_id source_key dataset_key slug key name title display_name url homepage source_url license license_name'
    ), 'id', 'dataset_id', 'source_dataset_id', 'source_dataset', 'source_key', 'dataset_key', 'slug', 'key', 'source_id', 'name') if source_table else {}
    external = keyed(records(source, 'external_card_meta',
                             'card_id source_dataset source_id source_url license'), 'card_id')
    paper_fields = columns(source, 'papers')
    identified_papers = bool(paper_fields & {'arxiv_id', 'paper_id', 'id'})
    papers = keyed(records(source, 'papers',
                           'arxiv_id paper_id id title journal_name crossref_journal journal crossref_doi doi pub_year publication_year'),
                   'arxiv_id', 'paper_id', 'id')
    paper_doi = {first(paper, 'crossref_doi', 'doi').lower().removeprefix('https://doi.org/') for paper in papers.values()} - {''}
    has_license = bool(field & {'license', 'source_license'} or 'license' in columns(source, 'external_card_meta') or
                       (source_table and columns(source, source_table) & {'license', 'license_name'}))
    per_source, cards = {}, {}
    for key, meta in registry.items():
        per_source[key] = dict(source=key, name=display(first(meta, 'name', 'display_name', 'title') or key),
            basis='来源登记表', url=safe_source_url(first(meta, 'url', 'homepage', 'source_url')),
            license=display(first(meta, 'license', 'license_name')), records=0, linked=0, missing_msc=0, generic_label=0)
    counts, types, labels, paper_time, observed_status = (Counter() for _ in range(5))
    by_source_kind, by_batch = defaultdict(Counter), defaultdict(Counter)
    batch_dates = {}
    same_ids, hashes, titles = (defaultdict(list) for _ in range(3))
    statement_fields = ('self_contained', 'statement', 'statement_raw', 'question', 'problem_text', 'verbatim_quote', 'original_quote')
    published = set()
    query_fields = """id canonical_uid title short_title label record_type entry_type source_type is_index
        msc_primary msc_secondary_json msc_secondary arxiv_id paper_id journal pub_year source_dataset
        source_dataset_id dataset_id source_key dataset_key source_name source_id source_url
        license source_license source_anchor quote_location locator content_hash statement_hash
        paper_time_status current_status batch_id ingest_batch_id imported_at ingested_at"""
    for row in records(source, 'problems', query_fields + ' ' + ' '.join(statement_fields)):
        cid = first(row, 'id')
        if not cid or cid in cards:
            raise ValueError('Missing or duplicate source card identifier')
        extra = external.get(cid, {})
        sid = first(row, 'source_dataset_id', 'dataset_id', 'source_dataset', 'source_key', 'dataset_key',
                    'source_name') or first(extra, 'source_dataset')
        paper_id = first(row, 'arxiv_id', 'paper_id')
        paper = papers.get(paper_id, {})
        journal = first(paper, 'journal_name', 'crossref_journal', 'journal') or first(row, 'journal')
        basis, name = '来源字段', sid
        if not sid and journal:
            sid, name, basis = 'journal:' + journal, journal, '期刊归组'
        if not sid and paper_id:
            sid, name, basis = 'paper', '已记录论文、来源集待核对', '论文关联'
        if not sid:
            sid = 'unknown'
            name, basis = '来源待核对', '无来源归组字段'
        group = per_source.setdefault(sid, dict(source=sid, name=display(name), basis=basis, url='', license='',
                                                 records=0, linked=0, missing_msc=0, generic_label=0))
        group['records'] += 1
        domain = first(row, 'msc_primary').upper()
        uid = first(row, 'canonical_uid')
        label = first(row, 'label').lower()
        explicit_kind = first(row, 'record_type', 'entry_type', 'source_type').lower().replace('-', '_')
        kind = ('index' if first(row, 'is_index').lower() in ('1', 'true') else
                explicit_kind if explicit_kind in KIND_LABELS else
                RECORD_TYPES.get(explicit_kind) or RECORD_TYPES.get(label) or 'unknown')
        context = ('题卡', cid, sid, domain, kind)
        cards[cid] = (uid, domain, sid, kind)
        memo = (context, sid)
        types[kind] += 1
        by_source_kind[sid][kind] += 1
        if field & {'batch_id', 'ingest_batch_id'}:
            batch = display(first(row, 'batch_id', 'ingest_batch_id') or '未记录批次')
            by_batch[sid, batch][kind] += 1
            if stamp := first(row, 'imported_at', 'ingested_at')[:10]:
                if re.fullmatch(r'\d{4}-\d{2}-\d{2}', stamp):
                    batch_dates[sid, batch] = min(stamp, batch_dates.get((sid, batch), stamp))
        labels[display(label or '未记录')] += 1
        paper_time[display(first(row, 'paper_time_status') or '未记录')] += 1
        observed_status[display(first(row, 'current_status') or '未记录')] += 1
        if not uid and 'canonical_uid' in field:
            counts['unlinked'] += 1
            flag('unlinked', *context)
        elif uid in retired:
            counts['retired_link'] += 1
            flag('retired_link', *context, detail='旧题号 ' + display(uid) + ' 记录为归并至 ' +
                 display(first(canonical_all[uid], 'merged_into')))
        elif uid and canonical_available and uid not in canonical:
            counts['orphan'] += 1
            flag('broken_link', *context)
        elif uid:
            counts['linked'] += 1
            group['linked'] += 1
        if not label and 'label' in field:
            counts['missing_label'] += 1
            flag('missing_label', *context)
        elif label in GENERIC:
            counts['generic_label'] += 1
            group['generic_label'] += 1
            flag('generic_label', *context, detail='原始标签为通用值 ' + display(label))
        if not domain and 'msc_primary' in field:
            counts['missing_msc'] += 1
            group['missing_msc'] += 1
            flag('missing_msc', *context)
        secondary = first(row, 'msc_secondary_json', 'msc_secondary')
        bad_secondary = False
        if secondary:
            try:
                codes = json.loads(secondary)
                bad_secondary = not isinstance(codes, list) or any(
                    not isinstance(code, str) or bad_msc(code.strip().upper()) for code in codes)
            except (TypeError, ValueError):
                bad_secondary = True
        if (domain and bad_msc(domain)) or bad_secondary:
            counts['invalid_msc'] += 1
            flag('invalid_msc', *context)
        body = first(row, *statement_fields)
        if kind != 'index' and not body and field.intersection(statement_fields):
            counts['missing_statement'] += 1
            flag('missing_statement', *context)
        anchor_fields = ('source_anchor', 'quote_location', 'locator')
        original_id = first(row, 'source_id') or first(extra, 'source_id')
        if kind != 'index' and field.intersection(anchor_fields) and not first(row, *anchor_fields) and not original_id:
            counts['missing_locator'] += 1
            flag('missing_locator', *context)
        if sid == 'unknown':
            counts['missing_source'] += 1
            flag('missing_source', *context)
        if has_license and not first(row, 'source_license', 'license') and not first(extra, 'license') and not group['license']:
            counts['missing_license'] += 1
            flag('missing_license', *context)
        if paper_id and paper_id not in papers and identified_papers:
            counts['missing_paper'] += 1
            flag('missing_paper', *context)
        if paper:
            published.add(paper_id)
        if original_id and sid != 'unknown':
            same_ids[sid, original_id].append(memo)
        fingerprint = first(row, 'content_hash', 'statement_hash')
        if not fingerprint and len(body) >= 25:
            normalized = ' '.join(unicodedata.normalize('NFKC', body).split())
            fingerprint = hashlib.sha256(normalized.encode()).hexdigest()
        if fingerprint:
            hashes[fingerprint].append(memo)
        title = ' '.join(unicodedata.normalize('NFKC', first(row, 'title', 'short_title')).casefold().split())
        if len(title) >= 12:
            titles[title].append(memo)

    n_cards = len(cards)
    for groups, issue, cross_source in (
        (same_ids, 'same_source_id', False), (hashes, 'same_text', False), (titles, 'cross_source_title', True),
    ):
        groups_count = 0
        for values in groups.values():
            if len(values) < 2 or (cross_source and len({sid for _, sid in values} - {'unknown'}) < 2):
                continue
            groups_count += 1
            for context, _ in values:
                flag(issue, *context, detail=f'{ISSUES[issue]} · 同组 {len(values)} 条')
        available = {'same_source_id': 'source_id' in field or bool(external),
                     'same_text': bool(field.intersection((*statement_fields, 'content_hash', 'statement_hash'))),
                     'cross_source_title': bool(field & {'title', 'short_title'})}[issue]
        metric(issue, ISSUES[issue] + '组', groups_count if available else None, basis='候选线索')

    metric('source_cards', '源库题卡与索引记录', n_cards, basis='problems 表')
    metric('source_canonical', '源库规范问题', len(canonical) if canonical_available else None, basis='canonical_problem 表中有效题号')
    metric('retired_canonical', '已归并的旧规范题号', len(retired)
           if 'merged_into' in columns(source, 'canonical_problem') else None, basis='canonical_problem.merged_into')
    metric('registered_sources', '登记来源', len(registry) if source_table else None, basis='来源登记表')
    metric('source_groups', '清单来源分组', sum(bool(row['records']) for row in per_source.values()), basis='逐条来源、期刊或未归属组')
    for key, title, enabled in (
        ('linked', '已关联题卡', 'canonical_uid' in field), ('unlinked', '未归并题卡', 'canonical_uid' in field),
        ('orphan', '归并目标缺失', canonical_available and 'canonical_uid' in field),
        ('retired_link', '引用旧题号的题卡', 'canonical_uid' in field and 'merged_into' in columns(source, 'canonical_problem')),
        ('missing_label', '缺原始标签', 'label' in field), ('generic_label', '通用标签', 'label' in field),
        ('missing_msc', '题卡缺主 MSC', 'msc_primary' in field),
        ('invalid_msc', '题卡 MSC 待核对', bool(field & {'msc_primary', 'msc_secondary_json', 'msc_secondary'})),
        ('missing_statement', '缺题面', bool(field.intersection(statement_fields))),
        ('missing_locator', '缺原文定位', bool(field & {'source_anchor', 'quote_location', 'locator'})),
        ('missing_source', '缺来源标识', bool(field & {'source_dataset_id', 'dataset_id', 'source_dataset',
            'source_key', 'dataset_key', 'source_name', 'journal', 'arxiv_id', 'paper_id'}) or bool(external)),
        ('missing_license', '缺许可信息', has_license),
        ('missing_paper', '论文关联未解析', bool(field & {'arxiv_id', 'paper_id'}) and identified_papers),
    ):
        metric('unlinked_cards' if key == 'unlinked' else key, title, counts[key] if enabled else None, n_cards, '源库题卡')

    canonical_cols = columns(source, 'canonical_problem')
    events = _optional_uids(source, 'status_event', 'canonical_uid')
    event_types = Counter(first(row, 'event_type') or '未记录' for row in records(source, 'status_event', 'event_type'))
    metric('status_events', '状态事件记录', source.execute('SELECT count(*) FROM status_event').fetchone()[0]
           if events is not None else None, basis='状态事件表')
    canon_states, canon_review = Counter(), Counter()
    for uid, row in canonical.items():
        rep = first(row, 'rep_card_id')
        linked, representative_msc, sid, kind = cards.get(rep, ('', '', '', 'unknown'))
        domain, status = first(row, 'msc_primary').upper(), first(row, 'status')
        canon_states[display(status or '未记录')] += 1
        canon_review[display(first(row, 'review_state') or '未记录')] += 1
        if 'rep_card_id' in canonical_cols and (not rep or rep not in cards or
                                                ('canonical_uid' in field and linked != uid)):
            counts['broken_rep'] += 1
            flag('broken_rep', '规范题', uid, sid, domain, kind)
        if 'msc_primary' in canonical_cols and not domain:
            counts['canonical_missing_msc'] += 1
            if linked == uid and representative_msc and not bad_msc(representative_msc):
                counts['canonical_msc_from_rep'] += 1
                flag('canonical_msc_from_rep', '规范题', uid, sid, representative_msc, kind,
                     f'代表题卡 {display(rep)} 有主 MSC {representative_msc}')
            else:
                flag('canonical_missing_msc', '规范题', uid, sid, domain, kind)
        if events is not None and status in ('open', 'solved') and uid not in events:
            counts['status_without_evidence'] += 1
            flag('status_without_evidence', '规范题', uid, sid, domain, kind, '来源库中未找到关联状态事件')
    for key, title, enabled in (
        ('broken_rep', '代表题卡关系待核查', 'rep_card_id' in canonical_cols),
        ('canonical_missing_msc', '规范题缺主 MSC', 'msc_primary' in canonical_cols),
        ('canonical_msc_from_rep', '代表题卡有可用主 MSC', 'msc_primary' in canonical_cols and 'msc_primary' in field),
        ('status_without_evidence', '开放或已解决状态无关联事件', events is not None and 'status' in canonical_cols),
    ):
        metric(key, title, counts[key] if enabled else None, len(canonical) if canonical_available else None, '源库规范题')

    def projection(db):
        return _uids(db, 'problems', 'problem_uid'), keyed(
            records(db, 'research_meta', 'uid review_state'), 'uid')

    archive_uids, archive_meta = projection(archive)
    trial_uids, trial_meta = projection(trial)
    if archive_uids != archive_meta.keys() or trial_uids != trial_meta.keys():
        raise ValueError('Archive or trial problem IDs do not match research_meta')
    releases = _optional_uids(trial, 'trial_releases', 'uid')
    if releases is not None and not releases <= trial_uids:
        raise ValueError('Trial release IDs are outside the trial snapshot')
    compare_trial = releases if releases is not None else trial_uids
    restricted = {uid for uid, row in archive_meta.items() if row.get('review_state') == 'blocked'}
    metric('archive_problems', '档案规范问题', len(archive_uids), basis='L188 档案快照')
    metric('archive_cards', '档案题卡', archive.execute('SELECT count(*) FROM research_cards').fetchone()[0]
           if 'id' in columns(archive, 'research_cards') else None, basis='L188 档案快照')
    metric('archive_restricted', '档案受限题', len(restricted), len(archive_uids), '档案 review_state=blocked')
    metric('trial_problems', '内测快照题目', len(trial_uids), basis='内测问题表')
    metric('trial_released', '内测已发布版本', len(releases) if releases is not None else None, len(trial_uids), '内测试读发布表')
    for key, uids in (
        ('source_not_in_archive', canonical.keys() - archive_uids if canonical_available else None),
        ('archive_not_in_source', archive_uids - canonical.keys() if canonical_available else None),
        ('archive_not_in_trial', archive_uids - compare_trial - restricted),
        ('restricted', restricted - compare_trial),
        ('trial_not_in_archive', compare_trial - archive_uids),
        ('restricted_in_trial', restricted & compare_trial),
    ):
        metric(key, ISSUES[key], len(uids) if uids is not None else None, basis='按规范题号比较所选快照')
        for uid in sorted(uids or []):
            _, domain, sid, kind = cards.get(first(canonical.get(uid, {}), 'rep_card_id'), ('', '', '', 'unknown'))
            flag(key, '规范题', uid, sid, domain, kind)

    metric('papers', '论文书目记录', len(papers) if identified_papers else None, basis='papers 表')
    metric('linked_papers', '题卡关联的论文', len(published) if identified_papers and field & {'arxiv_id', 'paper_id'} else None,
           basis='题卡论文键匹配')
    for key, title, fields in (
        ('missing_doi', '论文缺 DOI', ('crossref_doi', 'doi')),
        ('missing_year', '论文缺发表年', ('pub_year', 'publication_year')),
        ('missing_journal', '论文缺期刊', ('journal_name', 'crossref_journal', 'journal')),
    ):
        missing = [pid for pid, row in papers.items() if not first(row, *fields)]
        metric(key, title, len(missing) if paper_fields.intersection(fields) else None,
               len(papers) if paper_fields else None, '论文书目记录')
        if paper_fields.intersection(fields):
            for pid in missing:
                flag(key, '论文', pid)
    citation_available = {'cited_doi', 'citing_doi'} <= columns(source, 'citations')
    edges = source.execute("""SELECT count(*) FROM (SELECT DISTINCT lower(trim(cited_doi)), lower(trim(citing_doi))
        FROM citations WHERE trim(cited_doi)<>'' AND trim(citing_doi)<>'')""").fetchone()[0] if citation_available else None
    metric('citation_edges', '不同 DOI 引用边', edges, basis='论文级关系')
    metric('paper_dois', '有 DOI 的不同论文标识',
           len(paper_doi) if paper_fields & {'crossref_doi', 'doi'} else None, basis='规范化 DOI')
    cited = {first(row, 'cited_doi').lower().removeprefix('https://doi.org/') for row in
             records(source, 'citations', 'cited_doi citing_doi') if first(row, 'citing_doi')} - {''}
    stats_rows = columns(source, 'paper_cite_stats')
    stat_ids = {first(row, 'arxiv_id') for row in records(source, 'paper_cite_stats', 'arxiv_id')} - {''}
    stats = {first(row, 'crossref_doi').lower().removeprefix('https://doi.org/'): first(row, 'n_total')
             for row in records(source, 'paper_cite_stats', 'crossref_doi n_total')
             if first(row, 'crossref_doi')}
    metrics_enabled = {'crossref_doi', 'n_total'} <= stats_rows
    doi_enabled = bool(paper_fields & {'crossref_doi', 'doi'})
    metric('doi_with_citation', '有已记录引用边的论文 DOI', len(paper_doi & cited) if citation_available and doi_enabled else None,
           len(paper_doi) if doi_enabled else None, '论文 DOI')
    metric('doi_zero_citations', '统计记录为零被引的论文 DOI',
           sum(stats.get(doi) == '0' and doi not in cited for doi in paper_doi) if metrics_enabled and doi_enabled else None,
           len(paper_doi) if doi_enabled else None, '原库引文统计')
    metric('doi_no_citation_data', '暂无引用记录或统计的论文 DOI',
           len(paper_doi - cited - {doi for doi, value in stats.items() if value})
           if citation_available and metrics_enabled and doi_enabled else None,
           len(paper_doi) if doi_enabled else None, '论文 DOI，不可视为零被引')
    metric('paper_cite_stat_coverage', '有引文统计记录的论文', len(stat_ids & papers.keys()) if 'arxiv_id' in stats_rows else None,
           len(papers) if paper_fields else None, '按论文键')

    editorial_db = dbs.get('editorial')
    drafts = None
    draft_version = {}
    if editorial_db and {'uid', 'markdown'} <= columns(editorial_db, 'editorial'):
        drafts = set()
        for row in records(editorial_db, 'editorial', 'uid markdown in_source source_hash revision'):
            if first(row, 'markdown') and row.get('in_source', 1) == 1:
                uid = first(row, 'uid')
                drafts.add(uid)
                draft_version[uid] = (first(row, 'source_hash'), row.get('revision'))
    review_db = dbs.get('reviews')
    review_uids = _optional_uids(review_db, 'research_reviews', 'uid')
    metric('reading_drafts', '有阅读稿记录的档案题', len(drafts & archive_uids) if drafts is not None else None,
           len(archive_uids), '整理稿快照')
    metric('human_review_records', '有师生审校记录的档案题',
           len(review_uids & archive_uids) if review_uids is not None else None, len(archive_uids), '历史意见记录')
    can_bind_reviews = bool(drafts is not None and review_db and
                            {'uid', 'source_hash', 'draft_revision'} <= columns(review_db, 'research_reviews'))
    current_reviews = {
        first(row, 'uid') for row in records(review_db, 'research_reviews', 'uid source_hash draft_revision')
        if first(row, 'source_hash') and draft_version.get(first(row, 'uid')) ==
        (first(row, 'source_hash'), row['draft_revision'])
    } if can_bind_reviews else None
    metric('current_human_review_records', '有本版师生意见的档案题',
           len(current_reviews & archive_uids) if current_reviews is not None else None,
           len(archive_uids), '原文哈希与稿件修订匹配')
    archive_statements = {first(row, 'problem_uid'): row['statement']
                          for row in records(archive, 'problems', 'problem_uid statement')
                          if isinstance(row.get('statement'), str)}
    assignments = [(uid, topic) for topic, items in TOPIC_ASSIGNMENTS.items() for uid, assignment in items.items()
                   if uid in archive_statements and hashlib.sha256(archive_statements[uid].encode()).hexdigest()
                   == assignment.source_sha256]
    metric('pilot_topics', '已核对网页专题的档案题', len({uid for uid, _ in assignments})
           if 'statement' in columns(archive, 'problems') else None, len(archive_uids), '网页专题试点')
    metric('pilot_topic_links', '已核对题号与专题关联', len(assignments)
           if 'statement' in columns(archive, 'problems') else None, basis='多值网页专题试点')

    for row in per_source.values():
        row['source'] = display(row['source'])
        if 'canonical_uid' not in field:
            row['linked'] = None
        if 'msc_primary' not in field:
            row['missing_msc'] = None
        if 'label' not in field:
            row['generic_label'] = None
    distributions = {
        '记录类型': {KIND_LABELS[key]: value for key, value in sorted(types.items())},
        '原始卡片标签': dict(sorted(labels.items())) if 'label' in field else None,
        '原论文时点状态': dict(sorted(paper_time.items())) if 'paper_time_status' in field else None,
        '题卡当前状态记录': dict(sorted(observed_status.items())) if 'current_status' in field else None,
        '规范题当前状态记录': dict(sorted(canon_states.items())) if 'status' in canonical_cols else None,
        '规范题审校状态': dict(sorted(canon_review.items())) if 'review_state' in canonical_cols else None,
        '状态事件类型': dict(sorted(event_types.items())) if 'event_type' in columns(source, 'status_event') else None,
    }
    by_source = [dict(source=display(sid), name=per_source[sid]['name'], counts=dict(values))
                 for sid, values in sorted(by_source_kind.items())]
    batches = [dict(source=display(sid), name=per_source[sid]['name'], batch=batch,
                    date=batch_dates.get((sid, batch)), counts=dict(values))
               for (sid, batch), values in sorted(by_batch.items())]
    metric('input_files', '输入快照文件', len(dbs), basis='本次盘点的独立 SQLite 文件')
    metric('findings', '待整理发现', len(findings), basis='逐条检查结果；同一对象可有多项发现')
    return dict(metrics=metrics, distributions=distributions, source_types=by_source,
                batches=batches if field & {'batch_id', 'ingest_batch_id'} else None,
                issues=ISSUES, kinds=KIND_LABELS), list(per_source.values()), sorted(findings)


def build_inventory(store, inputs, valid_until=None, history=None):
    store = Path(store).resolve()
    can_record_failure = False
    try:
        if not set(REQUIRED) <= inputs.keys() or not inputs.keys() <= set(REQUIRED + OPTIONAL):
            raise ValueError('Source, archive and trial snapshots are required')
        if history is None:
            history = {}
        if not isinstance(history, dict):
            raise ValueError('History CSV inputs must be a mapping')
        paths = [Path(path).resolve() for path, _ in inputs.values()]
        paths += [Path(path).resolve() for path, _ in history.values()]
        same_store = store in paths or (store.exists() and any(
            path.exists() and store.samefile(path) for path in paths))
        if same_store or len(paths) != len(set(paths)):
            raise ValueError('Use separate files for all input snapshots, CSV registers and the inventory store')
        # Only a report store proven separate from every input may record a failure.
        can_record_failure = True
        paths = [path.resolve(strict=True) for path in paths]
        with ExitStack() as stack:
            dbs, snapshots, states = {}, {}, {}
            for key, (path, label) in sorted(inputs.items()):
                if not display(label):
                    raise ValueError('Each snapshot requires a date or version label')
                path = Path(path).resolve(strict=True)
                db, checksum, state = _snapshot(stack, path)
                dbs[key] = db
                snapshots[key] = {'label': display(label), 'sha256': checksum}
                states[path] = state
            summary, sources, findings = inspect(dbs)
            if any(_snapshot_state(path) != state for path, state in states.items()):
                raise ValueError('An input snapshot changed while the inventory was running')
        history_summary, history_findings = compare_history(history) if history else (None, [])
        findings = sorted(findings + history_findings)
        history_counts = {
            'history_current': history_summary['current']['count'],
            'history_differences': history_summary['differences']['count'],
            'history_overlap': history_summary['overlap_count'],
            'history_risk': history_summary['risk']['count'] if history_summary['risk'] else None,
            'history_risk_overlap': history_summary['risk_overlap_count'],
        } if history_summary else {}
        for key, (title, basis) in HISTORY_METRICS.items():
            summary['metrics'][key] = dict(
                title=title, count=history_counts.get(key), denominator=None, basis=basis)
        summary['metrics']['findings']['count'] = len(findings)
        summary.update(format=FORMAT, snapshots=snapshots, history=history_summary)
        if valid_until is not None:
            summary['valid_until'] = normalize_valid_until(valid_until)
        version = json.dumps({'summary': summary, 'sources': sorted(sources, key=lambda row: row['source']),
                              'findings': findings}, ensure_ascii=False, sort_keys=True).encode()
        revision = hashlib.sha256(version).hexdigest()
        publish(store, revision, summary, sources, findings)
        return revision
    except (ValueError, OSError, sqlite3.Error) as error:
        if can_record_failure:
            try:
                record_failure(store, error)
            except (OSError, sqlite3.Error):
                # Preserve the build error when the report store itself is unavailable.
                pass
        raise


def export_inventory(store, output):
    with closing(open_report(store)) as db:
        report = read_report(db)
        revision = report['revision']
        target = Path(output) / revision
        target.mkdir(parents=True, exist_ok=True)
        for name, headers, rows in (
            ('sources.csv', SOURCE_HEADERS, select_sources(db, revision)),
            ('findings.csv', FINDING_HEADERS, select_findings(db, revision, {}, None)),
        ):
            with (target / name).open('w', encoding='utf-8', newline='') as handle:
                handle.writelines(csv_rows(headers, rows))
        (target / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build')
    export = commands.add_parser('export')
    for command in (build, export):
        command.add_argument('--store', required=True, type=Path)
    for key in REQUIRED + OPTIONAL:
        build.add_argument(f'--{key}-db', type=Path, required=key in REQUIRED)
        build.add_argument(f'--{key}-label', required=key in REQUIRED)
    for key in ('current', 'differences', 'risk'):
        build.add_argument(f'--history-{key}-csv', type=Path)
        build.add_argument(f'--history-{key}-label')
    build.add_argument('--valid-until', help='timezone-aware ISO 8601 deadline; no default TTL is assumed')
    export.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'build':
            inputs = {}
            for key in REQUIRED + OPTIONAL:
                db, label = getattr(args, f'{key}_db'), getattr(args, f'{key}_label')
                if bool(db) != bool(label):
                    parser.error(f'Supply both --{key}-db and --{key}-label')
                if db:
                    inputs[key] = db, label
            history = {}
            for key in ('current', 'differences', 'risk'):
                csv_path = getattr(args, f'history_{key}_csv')
                label = getattr(args, f'history_{key}_label')
                if bool(csv_path) != bool(label):
                    parser.error(f'Supply both --history-{key}-csv and --history-{key}-label')
                if csv_path:
                    history[key] = csv_path, label
            if history and not {'current', 'differences'} <= history.keys():
                parser.error('History current and differences CSV inputs must be supplied together')
            print(build_inventory(args.store, inputs, valid_until=args.valid_until, history=history))
        else:
            print(export_inventory(args.store, args.out))
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
