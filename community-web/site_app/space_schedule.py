"""Private research meetings. Local calendar values are always Beijing time."""
import calendar
from datetime import date, datetime, timedelta, timezone
from secrets import token_hex
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse

from site_app.campus_inbox import question_card
from site_app.campus_spaces import ROOT, member, missing, render, room_for, text
from site_app.errors import ApiError
from site_app.space_board import HEADERS
from site_app.space_workroom import people
from site_app.writes import (_body, _check_staff_csrf, _db, _now, _private_error,
                             _require_posting_allowed, _run)

SCHEMA = """
CREATE TABLE IF NOT EXISTS room_meetings (
    id TEXT PRIMARY KEY, room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
    host TEXT NOT NULL REFERENCES users(forum_user_id), title TEXT NOT NULL,
    starts TEXT NOT NULL, ends TEXT NOT NULL, place TEXT NOT NULL, link TEXT NOT NULL,
    agenda TEXT NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 1,
    UNIQUE(room,id)
);
CREATE INDEX IF NOT EXISTS meetings_date ON room_meetings(room,starts);
CREATE TABLE IF NOT EXISTS room_rsvps (
    room TEXT NOT NULL, meeting TEXT NOT NULL, actor TEXT NOT NULL,
    answer TEXT NOT NULL CHECK(answer IN ('yes','maybe','no')),
    PRIMARY KEY(meeting,actor),
    FOREIGN KEY(room,meeting) REFERENCES room_meetings(room,id) ON DELETE CASCADE,
    FOREIGN KEY(room,actor) REFERENCES research_people(room,actor) ON DELETE CASCADE
);
"""
SCHEDULE = ROOT+'/{rid}/schedule'
DETAIL = SCHEDULE+'/{mid}'
REPLIES = {'yes':'参加', 'maybe':'待定', 'no':'不参加'}
TABS = {'upcoming':'近期会议', 'past':'已结束', 'cancelled':'已取消'}
PAGE = 12
ZONE = timezone(timedelta(hours=8))
VISIBLE = """ FROM room_meetings m JOIN users u ON u.forum_user_id=m.host
    WHERE m.room=:room AND NOT EXISTS (SELECT 1 FROM blocks b WHERE
        (b.blocker_id=m.host AND b.blocked_id=:actor) OR
        (b.blocker_id=:actor AND b.blocked_id=m.host))"""
SELECT = """SELECT m.*, CASE WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS organizer,
    (SELECT answer FROM room_rsvps WHERE meeting=m.id AND actor=:actor) AS reply"""


def now():
    return datetime.now(ZONE).strftime('%Y-%m-%dT%H:%M')


def lookup(conn, rid, actor, mid):
    row = conn.execute(SELECT+VISIBLE+' AND m.id=:id', dict(room=rid,actor=actor,id=mid)).fetchone()
    if not row:
        missing()
    return row


def parse_time(value):
    try:
        dt = datetime.fromisoformat(value)
        if not 2000 <= dt.year <= 2099 or dt.tzinfo or value != dt.isoformat(timespec='minutes'):
            raise ValueError
        return dt
    except (TypeError, ValueError):
        raise ApiError(422, 'date', '请选择有效的会议日期和时间。') from None


def fields(form, previous=None):
    title = text(form,'title',100)
    start, end = form.get('starts'), form.get('ends')
    if parse_time(end) <= parse_time(start):
        raise ApiError(422, 'date', '结束时间须晚于开始时间。')
    if end <= now() or (start < now() and (not previous or previous['starts'] != start)):
        raise ApiError(422, 'date', '请选择尚未过去的时间。')
    place, link, agenda = (str(form.get(k,'')).strip() for k in ('place','link','agenda'))
    if len(place)>160 or len(link)>1000 or len(agenda)>4000:
        raise ApiError(422, 'length', '会议地点、链接或议程过长。')
    if not place and not link:
        raise ApiError(422, 'location', '请填写会议地点或线上会议链接。')
    if link:
        try:
            url = urlsplit(link)
            if (url.scheme != 'https' or not url.hostname or url.username is not None or url.port == 0
                    or any(c.isspace() or ord(c)<32 or c=='\\' for c in link)):
                raise ValueError
        except ValueError:
            raise ApiError(422, 'link', '请填写有效的 HTTPS 会议链接。') from None
    return title, start, end, place, link, agenda


def write(conn, request, rid, mid, form):
    user = member(conn, request)
    actor = user['forum_user_id']
    room = room_for(conn, actor, rid)
    _check_staff_csrf(user,form)
    _require_posting_allowed(conn,user)
    action = form.get('action')
    row = lookup(conn,rid,actor,mid) if mid else None
    if row:
        if action != 'reply' and actor not in (row['host'], room['owner']):
            raise ApiError(403, 'forbidden', '只有发起人或空间创建人可以管理会议。')
        if row['cancelled'] or row['ends'] <= now() or str(form.get('revision')) != str(row['revision']):
            raise ApiError(409, 'changed', '会议已更新、取消或结束，请刷新后核对。')
    if (not row and action == 'create') or (row and action == 'edit'):
        data = fields(form,row)
        host = row['host'] if row else actor
        if conn.execute("""SELECT 1 FROM room_meetings WHERE room=? AND host=? AND title=?
                AND starts=? AND cancelled=0 AND id<>?""",(rid,host,*data[:2],mid or '')).fetchone():
            raise ApiError(409,'duplicate','已安排同名同时段的会议，请核对日程。')
        if row:
            if data[1:5] != tuple(row[k] for k in ('starts','ends','place','link')):
                conn.execute('DELETE FROM room_rsvps WHERE meeting=?',(mid,))
            conn.execute("""UPDATE room_meetings SET title=?,starts=?,ends=?,place=?,link=?,agenda=?,
                            revision=revision+1 WHERE id=?""", (*data,mid))
        else:
            mid = token_hex(12)
            conn.execute("""INSERT INTO room_meetings(id,room,host,title,starts,ends,place,link,agenda)
                            VALUES(?,?,?,?,?,?,?,?,?)""",(mid,rid,actor,*data))
    elif row and action == 'cancel' and form.get('confirm') == 'yes':
        conn.execute('UPDATE room_meetings SET cancelled=1,revision=revision+1 WHERE id=?',(mid,))
    elif row and action == 'reply' and form.get('answer') in tuple(REPLIES):
        conn.execute("""INSERT INTO room_rsvps(room,meeting,actor,answer) VALUES(?,?,?,?)
            ON CONFLICT(meeting,actor) DO UPDATE SET answer=excluded.answer""",(rid,mid,actor,form['answer']))
    else:
        raise ApiError(422, 'invalid', '请选择参会意向或确认会议操作。')
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?',(_now(),rid))
    return mid


def when(value):
    dt = datetime.fromisoformat(value)
    return f"{dt.month} 月 {dt.day} 日 周{'一二三四五六日'[dt.weekday()]}  {value[11:]}"


def describe(row, clock):
    state = ('已取消' if row['cancelled'] else '已结束' if row['ends']<=clock
             else '进行中' if row['starts']<=clock else '未开始')
    start, end = row['starts'], row['ends']
    label = start[:4]+' 年 '+when(start)
    if start[:10] == end[:10]:
        label += '\u00a0–\u00a0'+end[11:]
    else:
        label += ' – '+end[:4]+' 年 '+when(end)
    return dict(row, state=state, active=not row['cancelled'] and row['ends']>clock, label=label)


def listing(conn, rid, actor, clock, scope, month, day, page):
    try:
        first = date.fromisoformat((month or clock[:7])+'-01')
        if not 2000 <= first.year <= 2099 or scope not in (*TABS,'month') or page<1 or page>100000:
            raise ValueError
        selected = first.replace(day=day) if day else None
    except ValueError:
        raise ApiError(422,'date','请选择有效的日期或日程范围。') from None
    last = first.replace(day=calendar.monthrange(first.year,first.month)[1])
    after = last+timedelta(days=1)
    params = dict(room=rid,actor=actor,now=clock,first=first.isoformat()+'T00:00',after=after.isoformat()+'T00:00')
    between = ' AND m.cancelled=0 AND m.starts<:after AND m.ends>:first'
    marked = set()
    for row in conn.execute('SELECT m.starts,m.ends'+VISIBLE+between,params):
        a = max(first,date.fromisoformat(row['starts'][:10]))
        b = min(last,(datetime.fromisoformat(row['ends'])-timedelta(minutes=1)).date())
        marked.update(range(a.day,b.day+1))
    if selected:
        params.update(first=selected.isoformat()+'T00:00',after=(selected+timedelta(days=1)).isoformat()+'T00:00')
        scope = 'month'
    clause = {'upcoming':' AND m.cancelled=0 AND m.ends>:now','past':' AND m.cancelled=0 AND m.ends<=:now',
              'cancelled':' AND m.cancelled=1','month':between}[scope]
    count = conn.execute('SELECT count(*)'+VISIBLE+clause,params).fetchone()[0]
    pages = max(1,(count+PAGE-1)//PAGE)
    page = min(page,pages)
    order = 'DESC' if scope in ('past','cancelled') else 'ASC'
    rows = conn.execute(SELECT+VISIBLE+clause+f' ORDER BY m.starts {order},m.id LIMIT :limit OFFSET :offset',
                        dict(params,limit=PAGE,offset=(page-1)*PAGE))
    focus = selected or (date.fromisoformat(clock[:10]) if first.isoformat()[:7]==clock[:7] else first)
    local = datetime.fromisoformat(clock)
    suggested = max(local.replace(minute=0)+timedelta(hours=1), datetime(focus.year,focus.month,focus.day,19))
    return dict(meetings=[describe(r,clock) for r in rows],scope=scope,day=day,month=first.isoformat()[:7],
                first=first,previous=(first-timedelta(days=1)).isoformat()[:7],following=after.isoformat()[:7],
                weeks=calendar.Calendar().monthdayscalendar(first.year,first.month),marked=marked,
                today=int(clock[8:10]) if clock[:7]==first.isoformat()[:7] else 0,
                default_start=suggested.isoformat(timespec='minutes'),
                default_end=(suggested+timedelta(hours=1)).isoformat(timespec='minutes'),
                page=page,pages=pages,count=count)


def install(app):
    from site_app import space_minutes
    space_minutes.install(app)

    @app.get(SCHEDULE)
    @app.get(DETAIL)
    def schedule(request: Request, rid: str, scope: str = 'upcoming',
                 month: str = '', day: int = 0, page: int = 1):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn,request)
            actor = user['forum_user_id']
            room = room_for(conn,actor,rid)
            clock = now()
            data = dict(room=room,csrf=user['csrf'],tabs=TABS,replies=REPLIES,meeting=None,
                        question_info=question_card(conn,room['uid']))
            mid = request.path_params.get('mid')
            if mid:
                item = describe(lookup(conn,rid,actor,mid),clock)
                answers = dict(conn.execute('SELECT actor,answer FROM room_rsvps WHERE meeting=?',(mid,)))
                guests = [(p,answers.get(p['actor'])) for p in people(conn,rid,actor).values()]
                data.update(meeting=item,guests=guests,manage=actor in (room['owner'],item['host']),
                            attending=sum(answer=='yes' for _,answer in guests))
            else:
                data.update(listing(conn,rid,actor,clock,scope,month,day,page))
        return render(request,data,template='space_schedule.html')

    @app.get(DETAIL+'/check')
    def check(request: Request, rid: str, mid: str, panel: str = ''):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn,request)
            actor = user['forum_user_id']
            room_for(conn,actor,rid)
            row = lookup(conn,rid,actor,mid)
            result = dict(handle=user['handle'],revision=row['revision'],state=describe(row,now())['state'])
            if panel == 'tasks':
                from site_app.space_workroom import work_version
                result['stamp'] = work_version(conn,rid,'tasks')+':'+str(row['revision'])
            if panel == 'minutes':
                result['minutes'] = space_minutes.latest(conn,mid)
        return JSONResponse(result,headers=HEADERS)

    @app.post(SCHEDULE)
    @app.post(DETAIL)
    async def save(request: Request, rid: str):
        mid = request.path_params.get('mid')
        try:
            form = await _body(request)
            with _db(request) as conn:
                key = _run(conn,lambda:write(conn,request,rid,mid,form))
            dest = f'{ROOT}/{rid}/schedule/{key}'
        except ApiError as exc:
            if request.headers.get('accept')=='application/json':
                return JSONResponse({'message':exc.message},status_code=exc.status,headers=HEADERS)
            return _private_error(request,exc)
        if request.headers.get('accept')=='application/json':
            return JSONResponse({'location':dest},headers=HEADERS)
        return RedirectResponse(dest,status_code=303,headers=HEADERS)
