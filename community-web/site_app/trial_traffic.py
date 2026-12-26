"""Aggregate daily website traffic for the campus trial, without visitor identifiers."""
from contextlib import closing
from datetime import datetime, time, timedelta, timezone
import logging
import math
import sqlite3

from starlette.concurrency import run_in_threadpool


BEIJING = timezone(timedelta(hours=8))
COOKIE = '__Host-mathesis-day'
LOG = logging.getLogger(__name__)


def now():
    return datetime.now(BEIJING)


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS trial_daily_traffic (
        day TEXT PRIMARY KEY, visitors INTEGER NOT NULL, views INTEGER NOT NULL,
        started_at TEXT
    )''')
    stamp = now()
    conn.execute('''INSERT INTO trial_daily_traffic(day, visitors, views, started_at)
                    SELECT ?, 0, 0, ? WHERE NOT EXISTS (SELECT 1 FROM trial_daily_traffic)''',
                 (stamp.date().isoformat(), stamp.strftime('%Y-%m-%d %H:%M')))
    conn.execute('''CREATE INDEX IF NOT EXISTS campus_auth_by_date
                    ON campus_auth_events(occurred_at, action, actor_id)''')


def _increment(path, day, first):
    # Never create an empty database or hold up a reader behind a long write.
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=rw', uri=True, timeout=0.15)) as conn, conn:
        conn.execute('''INSERT INTO trial_daily_traffic(day, visitors, views) VALUES (?, ?, 1)
                        ON CONFLICT(day) DO UPDATE SET visitors=visitors+excluded.visitors, views=views+1''',
                     (day, int(first)))


async def count_page(request, response):
    if (request.method != 'GET' or response.status_code != 200
            or not response.headers.get('content-type', '').startswith('text/html')
            or request.url.path.split('/', 2)[1] in {'staff', 'api', 'static', 'health', 'internal'}
            or request.headers.get('sec-fetch-dest', 'document') != 'document'
            or 'prefetch' in (request.headers.get('sec-purpose', '') + request.headers.get('purpose', '')).lower()
            or ('text/html' not in request.headers.get('accept', '').lower()
                and request.headers.get('sec-fetch-dest') != 'document')):
        return
    stamp = now()
    day = stamp.date().isoformat()
    first = request.cookies.get(COOKIE) != day
    try:
        await run_in_threadpool(_increment, request.app.state.settings.db_path, day, first)
    except (sqlite3.Error, OSError):
        LOG.warning('Skipped campus traffic counter update')
        return
    if first:
        # Same value for all browsers today. Nothing links visits across dates.
        midnight = datetime.combine(stamp.date() + timedelta(days=1), time.min, BEIJING)
        response.set_cookie(COOKIE, day, max_age=math.ceil((midnight - stamp).total_seconds()),
                            secure=True, httponly=True, samesite='lax', path='/')


def _utc_boundary(day):
    return datetime.combine(day, time.min, BEIJING).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def report(conn, days=1, offset=0):
    stamp = now()
    end = stamp.date() - timedelta(days=offset)
    start = end - timedelta(days=days - 1)
    first = conn.execute('SELECT day, started_at FROM trial_daily_traffic ORDER BY day LIMIT 1').fetchone()
    since = datetime.fromisoformat(first['day']).date()
    traffic = {row['day']: row for row in conn.execute(
        'SELECT day, visitors, views FROM trial_daily_traffic WHERE day BETWEEN ? AND ?',
        (start.isoformat(), end.isoformat()))}
    auth = {row['day']: row for row in conn.execute('''
        SELECT date(occurred_at, '+8 hours') day,
               count(DISTINCT CASE WHEN action='registered' THEN actor_id END) registrations,
               count(DISTINCT CASE WHEN action='email_verified' THEN actor_id END) verified,
               count(DISTINCT CASE WHEN action='login_success' THEN actor_id END) logins,
               sum(action='login_success') successes
          FROM campus_auth_events
         WHERE occurred_at >= ? AND occurred_at < ?
           AND action IN ('registered', 'email_verified', 'login_success')
         GROUP BY day''', (_utc_boundary(start), _utc_boundary(end + timedelta(days=1))))}
    rows = []
    for i in range(days):
        date = end - timedelta(days=i)
        key = date.isoformat()
        if date < since:
            break
        visits = traffic.get(key)
        events = auth.get(key)
        rows.append(dict(day=key, visitors=visits['visitors'] if visits else 0,
                         views=visits['views'] if visits else 0, registrations=events['registrations'] if events else 0,
                         verified=events['verified'] if events else 0, logins=events['logins'] if events else 0,
                         successes=events['successes'] if events else 0))
    return dict(rows=rows, days=days, offset=offset, has_older=start > since,
                peak=max([1, *(row['visitors'] for row in rows)]),
                started=first['started_at'], updated=stamp.strftime('%Y-%m-%d %H:%M'))
