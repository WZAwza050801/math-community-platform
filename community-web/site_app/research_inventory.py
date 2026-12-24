"""Read and publish versioned, private catalog inventory reports."""

import csv
import io
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from fastapi import HTTPException, Query, Request
from fastapi.responses import StreamingResponse

ROUTE = '/staff/data-inventory'
PAGE_SIZE = 50
FINDING_COLUMNS = ('issue', 'object', 'object_id', 'source', 'domain', 'kind', 'detail')
FINDING_HEADERS = ('检查项', '记录层', '记录编号', '来源编号', 'MSC', '记录类型', '依据')
SOURCE_COLUMNS = ('source', 'name', 'basis', 'url', 'license', 'records', 'linked', 'missing_msc', 'generic_label')
SOURCE_HEADERS = ('来源编号', '来源名称', '归组依据', '来源网址', '许可', '题卡', '已归并', '缺主MSC', '通用标签')
SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory_reports (
    revision TEXT PRIMARY KEY, published_at TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory_publication (
    singleton INTEGER PRIMARY KEY CHECK (singleton=1),
    current TEXT NOT NULL REFERENCES inventory_reports,
    previous TEXT REFERENCES inventory_reports
);
CREATE TABLE IF NOT EXISTS inventory_sources (
    revision TEXT NOT NULL REFERENCES inventory_reports, source TEXT NOT NULL, name TEXT NOT NULL,
    basis TEXT NOT NULL, url TEXT, license TEXT, records INTEGER NOT NULL,
    linked INTEGER, missing_msc INTEGER, generic_label INTEGER,
    PRIMARY KEY (revision,source)
);
CREATE TABLE IF NOT EXISTS inventory_findings (
    revision TEXT NOT NULL REFERENCES inventory_reports, row_id INTEGER NOT NULL,
    issue TEXT NOT NULL, object TEXT NOT NULL, object_id TEXT NOT NULL, source TEXT NOT NULL,
    domain TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL,
    PRIMARY KEY (revision,row_id)
);
CREATE INDEX IF NOT EXISTS inventory_findings_issue ON inventory_findings(revision,issue,row_id);
CREATE INDEX IF NOT EXISTS inventory_findings_source ON inventory_findings(revision,source,row_id);
CREATE TABLE IF NOT EXISTS inventory_refresh (
    singleton INTEGER PRIMARY KEY CHECK (singleton=1),
    attempted_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('succeeded','failed')),
    revision TEXT REFERENCES inventory_reports,
    error_type TEXT,
    detail TEXT
);
"""


def _parse_time(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('valid_until must be a timezone-aware ISO 8601 timestamp')
    text = value.strip()
    if text.endswith(('Z', 'z')):
        text = text[:-1] + '+00:00'
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as error:
        raise ValueError('valid_until must be a timezone-aware ISO 8601 timestamp') from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('valid_until must be a timezone-aware ISO 8601 timestamp')
    return parsed.astimezone(timezone.utc)


def normalize_valid_until(value):
    return _parse_time(value).isoformat(timespec='seconds').replace('+00:00', 'Z')


def report_freshness(report, now=None):
    value = report.get('valid_until')
    if value is None:
        return 'unspecified'
    try:
        deadline = _parse_time(value)
    except ValueError:
        return 'invalid'
    current = now or datetime.now(timezone.utc)
    return 'expired' if current >= deadline else 'current'


def _write_refresh(db, status, revision=None, error=None):
    attempted_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    error_type = type(error).__name__ if error is not None else None
    detail = ' '.join(str(error).split())[:500] if error is not None else None
    db.execute('''INSERT INTO inventory_refresh
        VALUES (1,?,?,?,?,?)
        ON CONFLICT(singleton) DO UPDATE SET attempted_at=excluded.attempted_at,
            status=excluded.status,revision=excluded.revision,
            error_type=excluded.error_type,detail=excluded.detail''',
               (attempted_at, status, revision, error_type, detail))


def publish(store, revision, summary, sources, findings):
    store = Path(store)
    store.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(store, timeout=30)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(SCHEMA)
        with db:
            db.execute('BEGIN IMMEDIATE')
            active = db.execute('SELECT current FROM inventory_publication WHERE singleton=1').fetchone()
            if not active or active[0] != revision:
                if db.execute('SELECT 1 FROM inventory_reports WHERE revision=?', (revision,)).fetchone() is None:
                    db.execute('INSERT INTO inventory_reports VALUES (?,?,?)',
                               (revision, datetime.now(timezone.utc).isoformat(timespec='seconds'),
                                json.dumps(summary, ensure_ascii=False, sort_keys=True)))
                    db.executemany('INSERT INTO inventory_sources VALUES (?,?,?,?,?,?,?,?,?,?)',
                                   ((revision, *(row[key] for key in SOURCE_COLUMNS)) for row in sources))
                    db.executemany('INSERT INTO inventory_findings VALUES (?,?,?,?,?,?,?,?,?)',
                                   ((revision, row_id, *row) for row_id, row in enumerate(findings, 1)))
                db.execute('''INSERT INTO inventory_publication VALUES (1,?,?)
                    ON CONFLICT(singleton) DO UPDATE SET previous=current,current=excluded.current''',
                           (revision, active[0] if active else None))
            _write_refresh(db, 'succeeded', revision)


def record_failure(store, error):
    store = Path(store)
    store.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(store, timeout=30)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(SCHEMA)
        with db:
            db.execute('BEGIN IMMEDIATE')
            _write_refresh(db, 'failed', error=error)


def open_report(path):
    db = sqlite3.connect(Path(path).resolve(strict=True).as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    return db


def read_report(db):
    publication = db.execute('SELECT current,previous FROM inventory_publication WHERE singleton=1').fetchone()
    if not publication:
        raise ValueError('No published inventory')
    reports = []
    for revision in publication:
        if revision is None:
            reports.append(None)
            continue
        if not re.fullmatch(r'[0-9a-f]{64}', revision):
            raise ValueError('Invalid inventory revision')
        row = db.execute('SELECT published_at,payload FROM inventory_reports WHERE revision=?', (revision,)).fetchone()
        if not row:
            raise ValueError('Inventory version missing')
        reports.append(dict(json.loads(row['payload']), revision=revision, published_at=row['published_at']))
    current, previous = reports
    current['previous'] = previous
    return current


def read_refresh(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inventory_refresh'").fetchone() is None:
        return None
    row = db.execute('''SELECT attempted_at,status,revision,error_type,detail
        FROM inventory_refresh WHERE singleton=1''').fetchone()
    return dict(row) if row is not None else None


def select_sources(db, revision):
    return db.execute('''SELECT source,name,basis,url,license,records,linked,missing_msc,generic_label
        FROM inventory_sources WHERE revision=? ORDER BY records DESC,name,source''', (revision,))


def _finding_query(revision, filters):
    clauses, values = ['revision=?'], [revision]
    for field in ('source', 'issue', 'kind'):
        if filters.get(field):
            clauses.append(f'{field}=?')
            values.append(filters[field])
    if filters.get('domain'):
        clauses.append('domain LIKE ?')
        values.append(filters['domain'].upper() + '%')
    return ' WHERE ' + ' AND '.join(clauses), values


def select_findings(db, revision, filters, offset):
    where, values = _finding_query(revision, filters)
    if offset is None:
        return db.execute(f'SELECT {",".join(FINDING_COLUMNS)} FROM inventory_findings{where} ORDER BY row_id', values)
    total = db.execute('SELECT COUNT(*) FROM inventory_findings' + where, values).fetchone()[0]
    rows = db.execute(f'SELECT {",".join(FINDING_COLUMNS)} FROM inventory_findings{where}'
                      ' ORDER BY row_id LIMIT ? OFFSET ?', [*values, PAGE_SIZE, offset]).fetchall()
    return total, rows


def csv_rows(headers, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    yield '\ufeff' + buffer.getvalue()
    for row in rows:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow((("'" + value) if isinstance(value, str) and value.lstrip().startswith(
            ('=', '+', '-', '@', '\t', '\r', '\n')) else
            '无法统计' if value is None else value) for value in row)
        yield buffer.getvalue()


def _roles(conn, request):
    from site_app.writes import _optional_user
    user = _optional_user(conn, request)
    if not user or user['closed'] or not user['email_verified']:
        return []
    try:
        roles = json.loads(user['roles'])
    except (TypeError, ValueError):
        return []
    return roles if isinstance(roles, list) else []


def install(app, report_path):
    from site_app.main import _conn, _page

    path = Path(report_path)
    app.state.inventory_enabled = True

    def require_access(request):
        with _conn(request) as conn:
            if not any(role in _roles(conn, request) for role in ('staff', 'archive_editor')):
                raise HTTPException(404)

    def checked_filters(source, domain, kind, issue):
        if domain and not re.fullmatch(r'[0-9]{2}(?:[A-Za-z](?:[0-9]{0,2})?)?', domain):
            raise HTTPException(422, 'MSC 筛选格式无效。')
        return dict(source=source, domain=domain.upper(), kind=kind, issue=issue)

    @app.get(ROUTE)
    def inventory_page(request: Request, source: str = Query('', max_length=180),
                       domain: str = Query('', max_length=5), kind: str = Query('', max_length=50),
                       issue: str = Query('', max_length=90), offset: int = Query(0, ge=0)):
        require_access(request)
        filters = checked_filters(source, domain, kind, issue)
        report, refresh = None, None
        try:
            with closing(open_report(path)) as db:
                refresh = read_refresh(db)
                report = read_report(db)
                sources = list(select_sources(db, report['revision']))
                total, findings = select_findings(db, report['revision'], filters, offset)
        except (OSError, sqlite3.Error, ValueError, KeyError) as error:
            no_publication = isinstance(error, ValueError) and str(error) == 'No published inventory'
            return _page(request, 'research_inventory.html', {
                'report': None, 'refresh': refresh,
                'report_status': 'missing' if not path.exists() or no_publication else 'unavailable',
            })
        pagination = {key: value for key, value in filters.items() if value}
        links = {'export': ROUTE + '/export?' + urlencode(pagination),
                 'previous': ROUTE + '?' + urlencode({**pagination, 'offset': max(0, offset-PAGE_SIZE)})
                 if offset else None,
                 'next': ROUTE + '?' + urlencode({**pagination, 'offset': offset+PAGE_SIZE})
                 if offset + PAGE_SIZE < total else None}
        return _page(request, 'research_inventory.html', dict(
            report=report, refresh=refresh, freshness=report_freshness(report), sources=sources,
            findings=findings, total=total, filters=filters, links=links, route=ROUTE))

    @app.get(ROUTE + '/export')
    def inventory_export(request: Request, source: str = Query('', max_length=180),
                         domain: str = Query('', max_length=5), kind: str = Query('', max_length=50),
                         issue: str = Query('', max_length=90), table: str = Query('findings')):
        require_access(request)
        filters = checked_filters(source, domain, kind, issue)
        if table not in {'sources', 'findings'}:
            raise HTTPException(422, '未知导出表。')
        try:
            with closing(open_report(path)) as db:
                revision = read_report(db)['revision']
        except (OSError, sqlite3.Error, ValueError, KeyError):
            raise HTTPException(503, '盘点报告暂不可用。')

        def content():
            with closing(open_report(path)) as db:
                if table == 'sources':
                    yield from csv_rows(SOURCE_HEADERS, select_sources(db, revision))
                else:
                    yield from csv_rows(FINDING_HEADERS, select_findings(db, revision, filters, None))

        return StreamingResponse(content(), media_type='text/csv',
                                 headers={'Cache-Control': 'private, no-store',
                                          'Content-Disposition': f'attachment; filename="{table}-{revision}.csv"'})
