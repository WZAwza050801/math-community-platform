"""Campus-only news ordering over the same published articles as the archive."""
from collections import Counter
from datetime import datetime
import hashlib
import json
import re

from site_app.campus_news import select_field
from site_app.errors import ApiError
from site_app.news_feed import SUBJECTS
from site_app.read_api import (NEWS_KINDS, NEWS_TIMEZONE, _news_item, _news_problems,
                               _page, _published_news)


def _subject(row):
    if row['id'].startswith('arxiv-'):
        code = re.search(r'（math\.([A-Z]{2})）$', row['body'].partition('\n')[0])
        if code:
            return SUBJECTS.get(code[1])
    return next((name for name in SUBJECTS.values() if name in row['title']), None)


def _terms(title):
    words = set(re.findall(r'[a-z]{4,}', title.lower())) - {
        'with', 'from', 'over', 'some', 'their', 'using', 'between', 'based', 'under', 'theory'}
    for part in re.findall(r'[\u4e00-\u9fff]{2,}', title):
        words.update(part[i:i+2] for i in range(len(part)-1))
    return words - {'研究', '进展', '关于', '方法', '问题', '证明', '中的'}


def _activity(conn, actor):
    # Count distinct participants so a long exchange cannot dominate the chart.
    return {r['news_id']: r for r in conn.execute("""
        SELECT m.news_id,
          (SELECT count(*) FROM likes WHERE topic_id=t.id AND post_number=1) AS likes,
          (SELECT count(DISTINCT author_id) FROM posts
             WHERE topic_id=t.id AND post_number>1 AND state='published') AS participants,
          EXISTS(SELECT 1 FROM likes WHERE topic_id=t.id AND post_number=1 AND user_id=?) AS liked,
          EXISTS(SELECT 1 FROM topic_bookmarks WHERE topic_id=t.id AND user_id=?) AS saved,
          EXISTS(SELECT 1 FROM news_watches WHERE news_id=m.news_id AND user_id=?) AS watching
        FROM news_threads m JOIN topics t ON t.id=m.topic_id JOIN communities c ON c.id=t.community_id
        JOIN posts first ON first.topic_id=t.id AND first.post_number=1
        WHERE t.state='published' AND t.visibility='public' AND c.visibility='public'
          AND first.state='published'""", (actor, actor, actor))}


def ranked_list(conn, origin, user, mode, kind, field, cursor, include_problems):
    if kind not in NEWS_KINDS:
        raise ApiError(422, 'invalid_field', '请选择有效的新闻类型。')
    actor = user['forum_user_id'] if user and mode == 'personal' else None
    activity = _activity(conn, actor)
    pool = [r for r in _published_news(conn) if r['id'] in activity]
    subjects = {r['id']: _subject(r) for r in pool}
    interests = Counter()
    terms = Counter()
    for row in pool:
        a = activity[row['id']]
        weight = 2 * a['saved'] + a['liked'] + a['watching']
        if weight:
            if subjects[row['id']]:
                interests[subjects[row['id']]] += weight
            terms.update({word: weight for word in _terms(row['title'])})
    areas = {s.strip().casefold() for s in json.loads(user['research_areas']) if s.strip()} if actor else set()
    areas.update(label for code, label in SUBJECTS.items() if 'math.' + code.lower() in areas)
    rows = [r for r in pool if kind == 'all' or (kind == 'papers') == r['id'].startswith('arxiv-')]
    if field:
        rows = select_field(conn, rows, field, include_problems)
    today = datetime.now(NEWS_TIMEZONE).date()
    reasons = {}
    scores = {}
    for row in rows:
        key = row['id']
        a = activity[key]
        stamp = row['published_at']
        age = max(0, (today - datetime.fromisoformat(stamp).astimezone(NEWS_TIMEZONE).date()).days) if stamp else 0
        heat = (a['likes'] + 2 * a['participants']) / (1 + age / 7)
        subject = subjects[key]
        seen = bool(a['liked'] or a['saved'] or a['watching'])
        match = any(area in (subject or '') or area in row['title'].casefold() for area in areas)
        affinity = interests[subject] + sum(terms[w] for w in _terms(row['title']))
        if actor and not seen and (match or affinity):
            reasons[key] = '匹配你的研究方向' if match else '与你互动过的新闻相关'
        scores[key] = (int(match and not seen), affinity if not seen else 0, heat, stamp or '')
    rows.sort(key=lambda r: scores[r['id']], reverse=True)
    signature = json.dumps([mode, kind, field, hashlib.sha256((actor or '').encode()).hexdigest()[:16]])
    pages = {}
    keys, next_cursor = _page(conn, 'discovery:' + signature, [r['id'] for r in rows],
                              cursor, 6, page_links=pages)
    by_id = {r['id']: r for r in rows}
    items = []
    for rank, key in enumerate(keys, start=(pages.get('current', 1)-1)*6+1):
        if key not in by_id:
            continue
        row = by_id[key]
        item = _news_item(row, origin)
        item.update(rank=rank, reason=reasons.get(key), subject=subjects[key])
        if include_problems:
            item['problemUids'] = _news_problems(conn, row)
        items.append(item)
    return dict(items=items, nextCursor=next_cursor, total=len(rows), personalized=bool(reasons),
                hasHeat=any(score[2] for score in scores.values()))


def related(conn, item, include_problems):
    subject = _subject(item)
    terms = _terms(item['title'])
    problems = set(item['problemUids']) if include_problems else set()
    candidates = []
    for row in _published_news(conn):
        if row['id'] == item['id']:
            continue
        same = subject and _subject(row) == subject
        overlap = terms & _terms(row['title'])
        if problems.intersection(json.loads(row['problem_uids'])):
            priority, reason = 3, '关联同一问题'
        elif same:
            priority, reason = 2, subject
        elif overlap:
            priority, reason = 1, '相近主题'
        else:
            priority, reason = 0, '近期发布'
        candidates.append(((priority, len(overlap), row['published_at'] or ''),
                           dict(title=row['title'], slug=row['slug'], reason=reason)))
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return [card for _, card in candidates[:3]]
