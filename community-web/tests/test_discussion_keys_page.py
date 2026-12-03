import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / 'keys-thread.sqlite'
    script = Path(__file__).parents[1] / 'docs/worklog/l184/make-long-thread.py'
    subprocess.run([sys.executable, str(script), str(db), '--floors', '100'], check=True, capture_output=True)
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(db))
    monkeypatch.setenv('DEMO_FIXTURES', '0')
    monkeypatch.setenv('SESSION_SECRET', 'discussion-keys-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def test_arrow_keys_load_only_where_the_pager_exists(client):
    window = client.get('/discussions/102', params={'window': 1})
    assert window.status_code == 200
    assert 'nav class="discussion-pager"' in window.text
    assert '上一段' in window.text and '下一段' in window.text
    assert '/static/discussion-keys.js?v=l189-w822' in window.text
    assert '/static/discussion-keys.css?v=l189-w822' in window.text
    # 服务端不写 aria-keyshortcuts 或提示，全部由脚本在真实存在分页链接时添加
    assert 'aria-keyshortcuts' not in window.text
    assert 'discussion-pager__keys' not in window.text

    detail = client.get('/discussions/102')
    assert detail.status_code == 200
    assert 'nav class="discussion-pager"' not in detail.text
    assert 'discussion-keys.js' not in detail.text and 'discussion-keys.css' not in detail.text

    home = client.get('/')
    assert home.status_code == 200 and 'discussion-keys' not in home.text


def test_middle_last_and_filtered_windows_keep_the_same_contract(client):
    middle = client.get('/discussions/102', params={'postNumber': 60})
    assert 'id="post-60"' in middle.text
    assert 'before=49' in middle.text and 'after=69' in middle.text
    assert 'discussion-keys.js' in middle.text

    last = client.get('/discussions/102', params={'postNumber': 100})
    assert 'discussion-keys.js' in last.text
    assert 'id="post-100"' in last.text
    pager = last.text.split('nav class="discussion-pager"', 1)[1].split('</nav>', 1)[0]
    assert '下一段</a>' not in pager, '最后一窗不应有下一段链接'

    filtered = client.get('/discussions/102', params={'window': 1, 'author': 'lin-an'})
    assert 'discussion-keys.js' in filtered.text and '只看楼主' in filtered.text


def test_static_assets_are_served_and_stay_local(client):
    script = client.get('/static/discussion-keys.js')
    assert script.status_code == 200
    assert 'javascript' in script.headers['content-type']
    assert 'ArrowLeft' in script.text and 'ArrowRight' in script.text
    style = client.get('/static/discussion-keys.css')
    assert style.status_code == 200
    assert 'text/css' in style.headers['content-type']
    assert 'discussion-pager__keys' in style.text
