"""P44. Only public events, current releases and the associated literature are visible."""
import json
from urllib.parse import quote, urlencode

from fastapi import Request, Response

from site_app.campus_papers import materials
from site_app.errors import ApiError
from site_app.main import _conn, _origin, _page
from site_app.read_api import problem_detail
from site_app.trial_research_archive import document_ref

TABS = (('timeline', '证据时间线'), ('sources', '引用来源'), ('revisions', '修订记录'))


def metadata(archive, question):
    try:
        data = json.loads(archive.database.with_name('research-progress.json').read_text(encoding='utf-8'))
        record = data['questions'][question['uid']]
        if (record['card'], record['version'], record['content'], record['source'], record['paper']) == (
                question['original_card'], question['release_version'], question['release_sha256'],
                question['source_sha256'], question['paper_id']):
            return record, data['comparisons']
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return {}, {}


def position(doc):
    if doc['page']:
        return f"PDF 第 {doc['page']} 页"
    if doc['line_start']:
        end = '' if doc['line_start'] == doc['line_end'] else f"–{doc['line_end']}"
        return f"TeX 第 {doc['line_start']}{end} 行"
    return '见文献定位'


def progress(archive, request, uid, entry, tab):
    if tab not in dict(TABS):
        raise ApiError(422, 'invalid_field', '请选择有效的进展栏目。')
    question, release, primary, comparisons = materials(archive, request, uid)
    version = release['version']
    with _conn(request) as conn:
        conn.execute('BEGIN')
        problem = problem_detail(conn, _origin(request), uid, include_research=True)
        if problem['trialEdition']['version'] != version or problem['statement'] != release['markdown']:
            raise ApiError(404, 'not_found', '试读版已变更，请重新打开题目。')
        release_date = conn.execute("""SELECT date(created_at,'+8 hours') FROM trial_release_events
                                      WHERE uid=? AND version=?""", (uid, version)).fetchone()

    meta, dates = metadata(archive, question)
    base = '/problems/' + quote(uid, safe='')
    url = base + '/progress'
    paper = '/papers/' + document_ref(question['paper_id']) + '?' + urlencode({'uid': uid})
    scope = meta.get('scope') or '仅按所列文献的陈述和适用条件记录，后续进展待核对。'
    records = []

    def add(key, kind, title, dated, time_label, note, text, **extra):
        key = f'v{version}-{key}'
        records.append(dict(key=key, href=url + '/' + key, kind=kind, title=title, dated=dated,
                            time_label=time_label, note=note, text=text, **extra))

    if primary:
        add('original', '文献记录', '原始论文', meta.get('dated') or str(question['year']),
            '来源时点' if meta else '发表年份', primary['doc_id'] + ' · ' + position(primary),
            question['title'], doc=primary)
    for doc in comparisons:
        stamp = dates.get(doc['doc_id'], {})
        if stamp.get('digest') != doc['sha256']:
            stamp = {}
        name = stamp.get('version', doc['doc_id'])
        if stamp and doc.get('url'):
            doc['url'] = 'https://arxiv.org/pdf/' + name
        add('reference-' + doc['ref'], '文献记录', '对照文献', stamp.get('dated'),
            'arXiv 版本日期', name, doc['label'], doc=doc)

    for event in problem['events']:
        title = event['sourceTitle'] or '未注明来源'
        add('event-' + document_ref(event['id']), '研究记录', event['typeLabel'], event['occurredOn'],
            '事件日期', event['scopeLabel'] + ' · ' + event['verificationStatusLabel'], title, event=event)

    current = release_date[0] if release_date else None
    if meta.get('released') and meta['released'] != current:
        add('edition', '版本记录', '内测题面', meta['released'], '归档记录日期', f'第 {version} 版',
            release['title'], edition=True)
    review = '人工已审' if release['review'] == 'reviewed' else '待核对 · 试读'
    add('release', '版本记录', '试读版发布', current, '平台发布日期', f'第 {version} 版 · {review}',
        '当前可读版本。题面发布状态与数学结论的核验状态分别记录。', edition=True)

    records.sort(key=lambda r: r['dated'] or '9999')
    selected = next((r for r in records if r['key'] == entry), None)
    if entry and not selected:
        raise ApiError(404, 'not_found', '该进展记录不存在或已不属于当前试读版本。')
    visible = [r for r in records if tab == 'timeline' or
               (tab == 'sources' and 'doc' in r) or (tab == 'revisions' and 'edition' in r)]
    return dict(question=question, version=version, scope=scope, review=review, problem_url=base,
                progress_url=url, paper_url=paper, records=visible, selected=selected, tabs=TABS,
                tab=tab, primary_position=position(primary) if primary else '暂无定位')


def install(app, archive):
    @app.get('/problems/{uid}/progress')
    @app.get('/problems/{uid}/progress/{entry}')
    def page_progress(request: Request, uid: str, tab: str = 'timeline'):
        context = progress(archive, request, uid, request.path_params.get('entry'), tab)
        context['progress_version'] = context['version']
        response = _page(request, 'campus_progress.html', context)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/api/v1/problems/{uid}/progress/access')
    def progress_access(request: Request, uid: str, version: int, entry: str = ''):
        context = progress(archive, request, uid, entry, 'timeline')
        if context['version'] != version:
            raise ApiError(404, 'not_found', '题面已更新。')
        return Response(status_code=204, headers={'Cache-Control': 'private, no-store'})
