"""Campus notification cards and the two-pane private mailbox."""
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import quote

from site_app.research_access_l184 import may_read_candidates
from site_app.trial_editions import current

LOCAL = timezone(timedelta(hours=8))
QUESTION = re.compile(r'(?:/problems/([A-Za-z0-9_-]{1,80})|(?<![A-Za-z0-9_-])(op-\d{4}-\d{6}))(?![A-Za-z0-9_-])')


def local_time(stamp, relative=False):
    try:
        parsed = datetime.fromisoformat(stamp)
        moment = (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(LOCAL)
    except (ValueError, TypeError):
        return stamp or ''
    now = datetime.now(LOCAL)
    minutes = int((now - moment).total_seconds() // 60)
    if relative and 0 <= minutes < 60:
        return f'{minutes} 分钟前' if minutes else '刚刚'
    if relative and 60 <= minutes < 1440:
        return f'{minutes // 60} 小时前'
    days = (now.date() - moment.date()).days
    date = {0: '今天', 1: '昨天'}.get(days, moment.strftime('%Y-%m-%d'))
    if relative and days > 1 and moment.year == now.year:
        return f'{moment.month} 月 {moment.day} 日'
    return date if relative else f'{date} {moment:%H:%M}'


def question_card(conn, uid):
    edition = current(conn, uid)
    if edition:
        return dict(href='/problems/' + quote(uid, safe=''), number=uid.removeprefix('op-2026-'),
                    title=edition['title'], review='已核对' if edition['review'] == 'reviewed' else '待核对')


def shared_link(body):
    # Keep user-authored text inert except for complete, same-site resource paths.
    first, _, rest = body.partition('\n')
    path = rest.partition('\n')[0]
    if first.startswith('分享了') and re.fullmatch(
            r'/(?:problems/[A-Za-z0-9_-]{1,80}|papers/[A-Za-z0-9_-]{1,200}|discussions/[1-9][0-9]{0,17}'
            r'|news/(?:[A-Za-z0-9_-]{1,200}|arxiv-[0-9]{4}\.[0-9]{4,5})'
            r'|s/[a-f0-9]{32}|account/spaces/[a-f0-9]{24}(?:/board|/document/read)?)', path):
        return path


def problem_notice(conn, request, row):
    event, _, rest = (row['event_key'] or '').partition(':')
    if event == 'news-field' and row['kind'] == 'news':
        article = conn.execute("""SELECT n.slug,n.title FROM news n JOIN news_threads m ON m.news_id=n.id
            WHERE m.topic_id=? AND n.state='published'""", (row['topic_id'],)).fetchone()
        if article:
            return dict(pageHref='/news/'+quote(article['slug'], safe=''), pageLabel=article['title'])
        return {}
    if event == 'expert-due':
        from site_app.expert_actions import eligible
        user = conn.execute('SELECT * FROM users WHERE forum_user_id=?',(row['user_id'],)).fetchone()
        if getattr(request.app.state,'expert_index',None) and eligible(user) and may_read_candidates(conn,request):
            return dict(pageHref='/staff/review-tasks?late=1',pageLabel='查看逾期任务')
        return {}
    if event == 'contact-reply' and re.fullmatch('ct-[a-f0-9]{24}', rest):
        if conn.execute("SELECT 1 FROM contact_cases WHERE id=? AND user_id=? AND state='replied'",
                        (rest, row['user_id'])).fetchone():
            return dict(pageHref='/account/contact/'+rest, pageLabel='查看站务回复')
        return {}
    if event in ('space-mention', 'space-assign', 'space-review'):
        from site_app.space_workroom import notice
        return notice(conn, request, row)
    if event in ('spacejoin', 'joined'):
        rid = rest.partition(':')[0]
        if re.fullmatch('[0-9a-f]{24}', rid):
            if event == 'spacejoin':
                return dict(pageHref='/account/share/room/'+rid+'#invite', pageLabel='审核加入申请')
            return dict(pageHref='/account/spaces/'+rid, pageLabel='进入研究空间')
        return {}
    if event == 'room':
        return dict(pageHref='/account/spaces/invitations', pageLabel='查看空间邀请')
    if event == 'friend':
        if rest.startswith('request:') or row['body'] == '你收到了一条好友申请。':
            return dict(pageHref='/account/friends/requests', pageLabel='处理好友申请')
        return dict(pageHref='/account/friends', pageLabel='查看我的好友')
    if event not in ('trial-correction', 'trial-release') or not may_read_candidates(conn, request):
        return {}
    key, _, _ = rest.rpartition(':')
    if event == 'trial-correction':
        case = conn.execute("""SELECT uid,snapshot FROM campus_corrections
                               WHERE id=? AND user_id=? AND state<>'withdrawn'""", (key, row['user_id'])).fetchone()
        if not case:
            return {}
        href = '/account/problem-corrections/' + quote(key, safe='')
        if case['snapshot']:
            return dict(pageHref=href, pageLabel='查看试读稿纠错结果')
        card = question_card(conn, case['uid'])
    else:
        card = question_card(conn, key)
        href = card and card['href']
    if not card:
        return {}
    return dict(card=card, pageHref=href, pageLabel=f"题目 {card['number']} · {card['title']}")


def notification_details(conn, request, row):
    kind = row['kind']
    data = dict(when=local_time(row['created_at'], True), sender='站务小组')
    if kind == 'news':
        data.update(sender='数学新闻', **problem_notice(conn, request, row))
    elif kind in ('mention', 'reply'):
        # inbox_page already checked publication, visibility and blocking in this transaction.
        post = conn.execute("""SELECT t.title, CASE WHEN p.anonymous THEN '匿名用户'
                               WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS sender
                               FROM posts p JOIN topics t ON p.topic_id=t.id
                               JOIN users u ON u.forum_user_id=p.author_id
                               WHERE p.topic_id=? AND p.post_number=?""",
                            (row['topic_id'], row['post_number'])).fetchone()
        if post:
            actions = {'你关注的新闻有了新评论。': '评论了你关注的新闻',
                       '有人回复了你的新闻评论。': '回复了你的新闻评论',
                       '有人回复了你的主题。': '回复了你的讨论', '有人在公开讨论中提到了你。': '在讨论中提到了你',
                       '有人引用了你的楼层并提出质疑。': '引用了你的楼层并提出质疑'}
            data.update(sender=post['sender'], pageLabel=post['title'], body=actions.get(row['body'], row['body']))
    elif (row['event_key'] or '').startswith(('room:', 'spacejoin:', 'joined:', 'space-mention:', 'space-assign:', 'space-review:')):
        data.update(sender='研究空间', **problem_notice(conn, request, row))
    elif (row['event_key'] or '').startswith('expert-due:'):
        data.update(sender='审校提醒', **problem_notice(conn, request, row))
    elif (row['event_key'] or '').startswith('contact-reply:'):
        data.update(**problem_notice(conn, request, row))
    elif (row['event_key'] or '').startswith('friend:'):
        data.update(sender='好友助手', **problem_notice(conn, request, row))
    elif kind == 'review':
        data['sender'] = '专题编辑'
    elif (row['event_key'] or '').startswith(('trial-correction:', 'trial-release:')):
        data.update(sender='资料编辑', **problem_notice(conn, request, row))
    return data


def prepare_mailbox(conn, request, context):
    from site_app.messages import POLICIES, RULE_CODES, conversation_list, conversation_view, receive_policy
    from site_app.writes import _require_user

    user = _require_user(conn, request)
    if 'items' not in context:
        context.update(items=conversation_list(conn, user), policies=POLICIES,
                       policy=receive_policy(conn, user['forum_user_id']))
    context['ruleCodes'] = RULE_CODES
    context['create'] = request.query_params.get('new') == '1'
    if 'conversation' not in context and context['items'] and not context['create']:
        first = context['items'][0]
        context['conversation'] = conversation_view(conn, user, first['id'], mark_seen=False)
        context['previewUnread'] = first['unread']
    conversation = context.get('conversation')
    if not conversation:
        return
    images = {r[0] for r in conn.execute("""SELECT i.message_id FROM dm_images i
              JOIN dm_messages m ON m.id=i.message_id WHERE m.conversation_id=?""", (conversation['id'],))}
    for item in conversation['messages']:
        item['share'] = shared_link(item['body'])
        item['image'] = item['id'] in images
        item['time'] = local_time(item['time'])
    archive = getattr(request.app.state, 'trial_research_archive', None)
    if archive and may_read_candidates(conn, request):
        for item in reversed(conversation['messages']):
            link = re.search(r'/papers/([A-Za-z0-9_-]{1,200})(?![A-Za-z0-9_-])', item['body'])
            if link:
                context['sharedPaper'] = next((dict(title=p['title'], href='/papers/' + p['ref'])
                                               for p in archive.papers(request) if p['ref'] == link[1]), None)
                break
    for item in reversed(conversation['messages']):
        match = QUESTION.search(item['body'])
        if match:
            if may_read_candidates(conn, request):
                context['related'] = question_card(conn, match[1] or match[2])
            break
