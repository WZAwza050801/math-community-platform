"""P44 campus timeline on isolated, synthetic editions and evidence."""
from contextlib import closing
import json
import re
import sqlite3

import pytest

from scripts.campus_progress_index import stamp
from site_app.trial_research_archive import document_ref
from test_trial_research_archive import archive_reading


def test_stamp_matches_actual_version():
    line = 'arXiv:math/0205327v5  [math.GT]  8 Sep 2005'
    assert stamp(line, 'math/0205327') == ('math/0205327v5', '2005-09-08')
    with pytest.raises(ValueError):
        stamp(line, 'math/0205327v4')


def test_timeline_tabs_detail_and_current_binding(archive_reading):
    client, root, out = archive_reading
    with closing(sqlite3.connect(root / '题目档案.sqlite')) as db:
        version, card, content, source = db.execute("""SELECT release_version,original_card,release_sha256,
            source_sha256 FROM questions WHERE uid='b'""").fetchone()
        sha = db.execute("SELECT sha256 FROM documents WHERE doc_id='paper-shared'").fetchone()[0]
    data = dict(questions={'b': dict(version=version, card=card, content=content, source=source, paper='shared',
                                    scope='只核对合成特例', dated='2022', released='2025-01-01')},
                comparisons={'paper-shared': dict(digest=sha, version='1234.5678v1', dated='2023-05-01')})
    metadata = root / 'research-progress.json'
    metadata.write_text(json.dumps(data), encoding='utf8')
    path = '/problems/b/progress'
    comparison = path + '/v1-reference-' + document_ref('paper-shared')
    assert path in client.get('/problems/b').text
    assert path in client.get('/papers/' + document_ref('shared') + '?uid=b').text
    page = client.get(path)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert '只核对合成特例' in page.text and 'TeX 第 2–3 行' in page.text
    assert 'data-progress-version="1"' in page.text and '-progress1' in page.text
    access = '/api/v1' + path + '/access?version='
    assert client.get(access + '1&entry=v1-release').status_code == 204
    assert client.get(access + '2').status_code == 404
    assert client.get(access + '1&entry=missing').status_code == 404
    assert page.text.index('原始论文') < page.text.index('对照文献')
    sources = client.get(path + '?tab=sources')
    assert '2023-05-01' in sources.text and '试读版发布' not in sources.text
    changes = client.get(path + '?tab=revisions')
    assert '试读版发布' in changes.text and '原始论文' not in changes.text
    for key in ('original', 'edition', 'release'):
        assert client.get(path + '/v1-' + key).status_code == 200
    detail = client.get(comparison + '?tab=sources')
    assert 'Shared Paper comparison' in detail.text and 'no-store' in detail.headers['cache-control']
    assert '?tab=sources#v1-reference-' in detail.text and '资料/论文' not in detail.text
    assert client.get(path + '?tab=unknown').status_code == 422
    assert client.get(comparison.replace('/b/', '/a/')).status_code == 404
    assert client.get(path + '/v2-release').status_code == 404
    data['questions']['b']['content'] = 'wrong'
    metadata.write_text(json.dumps(data), encoding='utf8')
    assert '只核对合成特例' not in client.get(path).text
    assert client.get(path + '/v1-edition').status_code == 404
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE problems SET statement='edited' WHERE problem_uid='b'")
    assert client.get(path).status_code == client.get(comparison).status_code == 404
    assert client.get(access + '1').status_code == 404
    client.cookies.clear()
    for url in (path, comparison):
        assert client.get(url, follow_redirects=False).status_code == 303


def test_event_visibility_and_private_submission(archive_reading):
    client, _, out = archive_reading
    path = '/problems/a/progress'
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        for visible in (0, 1):
            db.execute("""INSERT INTO events(id,problem_uid,event_type,occurred_on,date_precision,scope,
                        statement_ref,source_title,source_href,verification_status,affects_overall,is_public)
                        VALUES(?, 'a','author_claim','2020-01-01','year','special_case','特例 A',?,
                        'javascript:bad()','submitted',0,?)""", (f'evt-{visible}', f'报告{visible}', visible))
    timeline = client.get(path)
    assert '报告0' not in timeline.text and '报告1' in timeline.text
    event = client.get(path + '/v1-event-' + document_ref('evt-1'))
    assert '特例 A' in event.text and 'javascript:bad' not in event.text
    assert client.get(path + '/v1-event-' + document_ref('evt-0')).status_code == 404
    form = client.get('/problems/a/correction?version=1&kind=evidence')
    assert '提交新证据' in form.text and 'name="source"' in form.text
    data = dict(re.findall(r'type="hidden" name="([^"]+)" value="([^"]+)"', form.text))
    data.update(location='定理 2', body='私有研究证据')
    assert client.post('/problems/a/correction', data=data).status_code == 422
    data['source'] = '合成书目 2025'
    receipt = client.post('/problems/a/correction', data=data, follow_redirects=False)
    assert receipt.status_code == 303
    assert '私有研究证据' in client.get(receipt.headers['location']).text
    assert '私有研究证据' not in client.get(path).text
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='reader'")
    assert client.get(path + '/v1-original').status_code == 403
