"""P49 notebook read model for the campus account shell."""
from datetime import datetime, timedelta, timezone

from site_app.errors import ApiError
from site_app.problem_workspace import list_notes
from site_app.textutil import parse_blocks, render_blocks
from site_app.trial_editions import current


LOCAL = timezone(timedelta(hours=8))


def split_title(body):
    first, sep, rest = body.partition('\n')
    if first.startswith('# ') and sep and len(first) <= 162:
        return first[2:].rstrip('\r'), rest
    return '', body


def markdown(payload):
    body = payload.get('body')
    title = str(payload.get('subject', '')).strip()
    if len(title) > 160 or '\n' in title or '\r' in title:
        raise ApiError(422, 'invalid_field', '标题限一行，最多 160 字。')
    if title and isinstance(body, str) and body.strip():
        return '# ' + title + '\n' + body
    return body


def preview(body):
    blocks = parse_blocks(body)
    for block in blocks:
        for item in block.get('inlines', []):
            if item.get('media') == 'image':
                # Opening a private notebook must not contact a remote image host.
                item.pop('media')
                item['text'] = '查看图片 · ' + (item['text'] or '原图')
    return render_blocks(blocks)


def notebook(conn, owner, *, selected_id, creating, uid, draft):
    notes = list_notes(conn, owner)
    today = datetime.now(LOCAL).date()
    selected = None
    for note in notes:
        stamp = datetime.fromisoformat(note['updatedAt']).astimezone(LOCAL)
        days = (today - stamp.date()).days
        note['day'] = ('今天' if days == 0 else '昨天' if days == 1 else
                       stamp.strftime('%m 月 %d 日' if stamp.year == today.year else '%Y-%m-%d'))
        note['time'] = stamp.strftime('%Y-%m-%d %H:%M')
        note['heading'] = (note['body'].strip().split('\n', 1)[0].lstrip('# ').strip()[:80]
                           or '未命名笔记')
        if note['noteId'] == selected_id:
            selected = note
    if selected_id and not selected:
        raise ApiError(404, 'not_found', '笔记不存在。')
    if not creating and not selected and notes:
        selected = notes[0]

    choices = []
    source = None
    rendered = ''
    if selected:
        source = current(conn, selected['problemUid'])
        _, content = split_title(selected['body'])
        rendered = preview(content)
    else:
        for row in conn.execute('SELECT uid FROM trial_releases ORDER BY uid'):
            edition = current(conn, row['uid'])
            if edition:
                choices.append((row['uid'], edition['title']))
    body = draft if draft is not None else selected['body'] if selected else ''
    subject, content = split_title(body)
    return dict(notes=notes, selected=selected, source=source, choices=choices, rendered=rendered,
                subject=subject, content=content, createUid=uid)
