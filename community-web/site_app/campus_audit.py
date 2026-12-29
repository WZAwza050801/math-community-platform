"""Read-only cross-role operation history for campus permission administrators."""
from datetime import date, datetime, timedelta, timezone
import json
from urllib.parse import urlencode

from fastapi import Request

from site_app.campus_inbox import LOCAL
from site_app.campus_roles import MANAGER, LABELS, MANAGED
from site_app.errors import ApiError
from site_app.expert_actions import ACTIONS as EXPERT
from site_app.trial_corrections import _actor
from site_app.writes import _db, _html


ROOT = '/staff/audit'
SIZE = 25
ROLES = {**MANAGED, MANAGER:LABELS[MANAGER], 'shared':'审校或发布', 'overall_verifier':'总体核验员'}
REVIEW = {'approve':'通过', 'return':'退回'}
ACTIONS = {
    'handling': ('反馈', {'start':'开始处理'}),
    'feedback': ('反馈', {'reply':'站内回复', 'close':'办结', 'mail':'提交邮件回复'}),
    'correction': ('题目纠错', {'transfer':'从反馈转入', 'take':'开始审校', 'propose':'提交修订',
                               'reject':'驳回', 'approve':'审核通过', 'publish':'发布修订'}),
    'reading': ('阅读版纠错', {'take':'开始审校', 'accept':'采纳', 'reject':'驳回', 'confirm':'确认处理'}),
    'expert': ('专家审校', {**EXPERT, 'rollback':'回滚版本', 'deadline':'设置截止日',
                      'clear_due':'清除截止日', 'remind':'发送逾期提醒'}),
    'link': ('关联讨论', {'add':'添加'}),
    'link_change': ('关联讨论', {'withdraw':'撤下', 'restore':'恢复', 'correct':'更正'}),
    'event': ('研究进展', {'add':'添加'}),
    'review': ('主题审核', REVIEW),
    'reply': ('回复审核', {**REVIEW, 'legacy':'结果未留存'}),
    'topic': ('主题管理', {'lock':'锁定', 'unlock':'解锁', 'pin':'置顶', 'unpin':'取消置顶',
             'exclude_hot':'移出热门', 'include_hot':'恢复热门', 'feature':'加精', 'unfeature':'取消加精',
             'withdraw_topic':'撤下', 'restore_topic':'恢复', 'highlight':'高亮', 'unhighlight':'取消高亮',
             'move_topic':'移动'}),
    'floor': ('楼层管理', {'withdraw':'撤下', 'restore':'恢复'}),
    'post': ('楼层更正', {'published':'发布', 'returned':'退回'}),
    'report': ('帖子举报', {'uphold':'认定违规', 'close':'关闭'}),
    'appeal': ('申诉', {'uphold':'维持', 'reverse':'撤销', 'adjust':'调整'}),
    'message': ('私信举报', {'close':'办结'}),
    'notice': ('公告', {'create':'创建', 'save':'保存', 'publish':'发布', 'withdraw':'撤下'}),
    'tag': ('标签', {'create':'创建', 'retire':'停用', 'restore':'恢复'}),
    'tag_topic': ('主题标签', {'assign':'设置', 'clear':'清空'}),
    'news_mail': ('新闻邮件', {'retry':'重新排队'}),
    'roles': ('账号权限', {'change':'调整'}),
}
OBJECTS = {'roles':'账号', 'expert':'题目', 'link':'题目', 'link_change':'题目', 'event':'题目',
           'topic':'主题', 'floor':'主题', 'review':'主题', 'reply':'主题', 'tag_topic':'主题',
           'notice':'公告', 'tag':'标签'}
RELATED = {'correction':'题目', 'reading':'题目', 'expert':'指派给', 'link':'主题', 'link_change':'主题',
           'event':'进展', 'floor':'楼层', 'reply':'楼层', 'post':'帖子', 'report':'裁决', 'appeal':'裁决',
           'tag_topic':'标签'}


def _boundary(day, end=False):
    moment = datetime.combine(date.fromisoformat(day), datetime.min.time(), LOCAL)
    if moment.date().isoformat() != day:
        raise ValueError
    return (moment + timedelta(days=int(end))).astimezone(timezone.utc).isoformat().replace('+00:00','Z')


def _entry(row):
    title, choices = ACTIONS[row['area']]
    def delta(field):
        return [LABELS.get(role, '其他权限') for role in json.loads(row[field] or '[]')]
    return dict(row, title=title, result=choices.get(row['action'], '已处理'),
                object_label=OBJECTS.get(row['area'],'单号'), related_label='主审' if row['area']=='expert' and
                row['action'] in ('deadline','clear_due','remind') else RELATED.get(row['area']),
                time=datetime.fromisoformat(row['occurred_at']).astimezone(LOCAL).strftime('%Y-%m-%d %H:%M:%S'),
                grants=delta('granted'), revokes=delta('revoked'))


def _query(db, role, event, actor, target, start, end, page):
    actor, target = actor.strip(), target.strip()
    where, args = ['1'], []
    if (role and role not in ROLES) or max(len(actor),len(target))>128 or not (actor+target).isprintable():
        raise ApiError(422,'invalid_filter','请检查岗位、操作人和对象编号。')
    if role:
        if role in ('archive_editor','archive_publisher'):
            where.append("a.role IN (?, 'shared')")
        else:
            where.append('a.role=?')
        args.append(role)
    if event:
        area, _, action = event.partition('.')
        if area not in ACTIONS or action not in ACTIONS[area][1]:
            raise ApiError(422,'invalid_filter','请从列表中选择操作。')
        where.append('a.area=? AND a.action=?')
        args.extend((area,action))
    if actor:
        if actor.startswith('id:'):
            where.append('a.actor=?')
            args.append(actor[3:])
        else:
            where.append('(u.handle=? COLLATE NOCASE OR a.actor=?)')
            args.extend((actor.removeprefix('@'),actor))
    if target:
        where.append('(instr(a.object_id,?) OR instr(a.related,?) OR t.handle=? COLLATE NOCASE)')
        args.extend((target,target,target.removeprefix('@')))
    try:
        if start:
            where.append('a.occurred_at>=?')
            args.append(_boundary(start))
        if end:
            where.append('a.occurred_at<?')
            args.append(_boundary(end,True))
        if start and end and start>end:
            raise ValueError
    except (ValueError, OverflowError):
        raise ApiError(422,'invalid_filter','请检查起止日期。结束日期不能早于开始日期。') from None
    source = """ FROM campus_audit_log a
        LEFT JOIN users u ON a.actor=u.forum_user_id AND u.closed=0
        LEFT JOIN users t ON a.area='roles' AND a.object_id=t.forum_user_id AND t.closed=0
        WHERE """ + ' AND '.join(where)
    total = db.execute('SELECT count(*)'+source,args).fetchone()[0]
    pages = max(1,(total+SIZE-1)//SIZE)
    page = max(1,min(page,pages))
    rows = db.execute('SELECT a.*,u.handle,t.handle AS target_handle'+source+
                      ' ORDER BY a.occurred_at DESC,a.id DESC LIMIT ? OFFSET ?', [*args,SIZE,(page-1)*SIZE])
    filters = dict(role=role,event=event,actor=actor,target=target,start=start,end=end)
    def link(n):
        return ROOT+'?'+urlencode(dict(filters,page=n))
    return dict(filters, rows=[_entry(r) for r in rows], roles=ROLES, actions=ACTIONS, total=total,
                page=page, pages=pages, previous=link(page-1) if page>1 else None,
                more=link(page+1) if page<pages else None)


def install(app):
    @app.get(ROOT)
    def history(request: Request, role: str='', event: str='', actor: str='', target: str='',
                start: str='', end: str='', page: int=1):
        with _db(request) as db:
            db.execute('BEGIN')
            _actor(db,request,MANAGER)
            context = _query(db,role,event,actor,target,start,end,page)
        return _html(request,'campus_audit.html',context)
