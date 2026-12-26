"""Campus bibliography and the paper reader's selected, version-bound question."""
from contextlib import closing
import re
from urllib.parse import urlencode

from fastapi.responses import Response

from site_app.errors import ApiError
from site_app.trial_research_archive import _unavailable, document_ref

# The six covers on the first screen follow P42. Other papers follow the archive.
_FEATURED = ('2205.09102', '1008.1378', '1808.02179', '1212.5216', '1912.00590', '1609.07802')
_ARXIV = re.compile(r'(?:[0-9]{4}\.[0-9]{4,5}|[a-zA-Z.-]+/[0-9]{7})(?:v[0-9]+)?')


def library(papers, q, field, year):
    q = q.strip()
    fields = sorted({p['field'] for p in papers})
    years = sorted({str(p['year']) for p in papers}, reverse=True)
    if len(q) > 160 or (field and field not in fields) or (year and year not in years):
        raise ApiError(422, 'invalid_field', '请核对论文关键词、领域和年份。')
    query = q.casefold().removeprefix('arxiv:').removeprefix('https://doi.org/').strip()
    terms = [re.sub(r'v[0-9]+$', '', query)] if _ARXIV.fullmatch(query) else query.split()
    results = []
    for paper in papers:
        if (field and paper['field'] != field) or (year and str(paper['year']) != year):
            continue
        target = ' '.join(paper[k] or '' for k in ('title', 'authors', 'paper_id', 'doi')).casefold()
        if all(word in target for word in terms):
            results.append(paper)
    results.sort(key=lambda p: _FEATURED.index(p['paper_id']) if p['paper_id'] in _FEATURED else len(_FEATURED))
    return dict(papers=results, total=sum(p['count'] for p in results), q=q, field=field, year=year,
                fields=fields, years=years, export_href='/papers?' + urlencode(
                    dict(q=q, field=field, year=year, export='ris')))


def bibliography(papers):
    lines = []
    for p in papers:
        lines.extend(['TY  - JOUR', 'TI  - ' + p['title']])
        lines.extend('AU  - ' + name.strip() for name in p['authors'].split(',') if name.strip())
        lines.extend(['PY  - ' + str(p['year']), 'JO  - ' + p['journal']])
        if p['doi']:
            lines.append('DO  - ' + p['doi'])
        if _ARXIV.fullmatch(p['paper_id']):
            lines.append('UR  - https://arxiv.org/abs/' + p['paper_id'])
        lines.extend(['ER  - ', ''])
    return Response('\r\n'.join(line.replace('\n', ' ').replace('\r', ' ') for line in lines),
                    media_type='application/x-research-info-systems; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="mathesis-papers.ris"',
                             'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


def reader(archive, request, paper, uid):
    uid = uid or paper['items'][0]['uid']
    if not any(item['uid'] == uid for item in paper['items']):
        raise _unavailable()
    question, release, primary, comparisons = materials(archive, request, uid)
    if question['paper_id'] != paper['paper_id']:
        raise _unavailable()
    citation = f"{paper['authors']}. {paper['title']}. {paper['journal']} ({paper['year']})."
    if paper['doi']:
        citation += ' https://doi.org/' + paper['doi']
    return dict(paper=paper, question=question, release=release, primary=primary,
                comparisons=comparisons, citation=citation)


def materials(archive, request, uid):
    question, release = archive._question(request, uid)
    with closing(archive._db()) as db:
        rows = db.execute('SELECT doc_id,role,label FROM evidence WHERE uid=? ORDER BY role,doc_id', (uid,)).fetchall()
    primary, comparisons = None, []
    for row in rows:
        ref = document_ref(row['doc_id'])
        try:
            item = archive._document(uid, question, ref)
        except ApiError:
            continue
        if _ARXIV.fullmatch(item['doc_id']):
            path = 'pdf/' if item['kind'] == 'PDF' else 'abs/'
            page = '#page=' + str(item['page']) if item['page'] else ''
            item['url'] = 'https://arxiv.org/' + path + item['doc_id'] + page
        if not archive.index_only:
            item['read_href'] = f'/problems/{uid}/evidence/{ref}'
        if row['role'] == '代表原文':
            primary = item
        else:
            comparisons.append(item)
    return question, release, primary, comparisons
