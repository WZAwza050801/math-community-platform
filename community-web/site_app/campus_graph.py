"""Member-only reading associations for currently released problem versions."""
import hashlib
import json
from pathlib import Path

from site_app.errors import ApiError
from site_app.trial_editions import current

LAYERS = {'domain': '基础领域', 'skill': '核心知识', 'use': '本题关联', 'problem': '研究题目'}


def _catalog(request):
    if not getattr(request.app.state, 'trial_full_catalog', False):
        return {}
    path = Path(request.app.state.settings.db_path).with_name('reading-graph.json')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _matches(question, release, card):
    return (isinstance(question, dict) and release and card and question.get('rep_card') == card and question.get('skills')
            and all(question.get(k) == release[k] for k in ('version', 'content_sha', 'source_sha')))


def available(conn, request, uid):
    question = _catalog(request).get(uid)
    if not question:
        return False
    card = conn.execute('SELECT rep_card FROM research_meta WHERE uid=?', (uid,)).fetchone()
    return bool(card and _matches(question, current(conn, uid), card[0]))


def _key(layer, label):
    return layer + '-' + hashlib.sha256(label.encode()).hexdigest()[:16]


def graph(uid, question):
    nodes = {}
    edges = []

    def add(layer, label, text):
        key = _key(layer, label)
        if key not in nodes:
            nodes[key] = dict(key=key, layer=layer, label=label, text=text,
                              href=f'/mathlib-graph/{uid}/nodes/{key}')
        return key

    target = add('problem', question['title'], question['field'] + ' · ' + question['topic'])
    for skill in question['skills']:
        domain = add('domain', skill['domain'] or question['field'], '本题阅读建议涉及的数学领域。')
        concept = add('skill', skill['name'], skill['notes'])
        usage = add('use', skill['use'] or question['topic'],
                    skill['notes'] if skill['use'] else question['title'])
        for pair in ((domain, concept), (concept, usage), (usage, target)):
            if pair not in edges:
                edges.append(pair)
    return nodes, edges


def context(request, uid=None, node_id=None):
    from site_app.trial_research_archive import TrialResearchArchive

    data = _catalog(request)
    # This projection checks membership, source, current text and any required approval.
    releases = TrialResearchArchive._release_projection(request) if data else {}
    choices = {key: value for key, value in data.items() if key in releases
               and _matches(value, releases[key], releases[key]['rep_card'])}
    if uid is None:
        if not choices:
            return {'question': None}
        uid = next(iter(choices))
    if uid not in choices:
        raise ApiError(404, 'not_found', '当前版本的阅读图谱暂不可用。')
    question = choices[uid]
    nodes, edges = graph(uid, question)
    if node_id and node_id not in nodes:
        raise ApiError(404, 'not_found', '当前图谱中没有这个节点。')
    selected = nodes[node_id] if node_id else next(n for n in nodes.values() if n['layer'] == 'skill')
    neighbors = []
    related = []
    skill = None
    if node_id:
        neighbors = [nodes[b if a == node_id else a] for a, b in edges if node_id in (a, b)]
        if selected['layer'] == 'skill':
            skill = next(s for s in question['skills'] if s['name'] == selected['label'])
            related = [(other, q['title']) for other, q in choices.items() if other != uid
                       and any(s['name'] == selected['label'] for s in q['skills'])]
    return {
        'uid': uid, 'question': question, 'choices': choices, 'layers': LAYERS, 'edges': edges,
        'nodes': list(nodes.values()), 'selected': selected, 'detail': bool(node_id),
        'neighbors': neighbors, 'skill': skill, 'related': related,
    }
