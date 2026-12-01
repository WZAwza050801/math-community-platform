import io
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from site_app.db import init_db
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'avatars.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'avatar-synthetic-test-only')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    assert client.post('/login', data={'email': email, 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303


def form_values(client):
    page = client.get('/account/avatar')
    assert page.status_code == 200
    token = re.search(r'name="avatarCsrf" value="([^"]+)"', page.text).group(1)
    version = re.search(r'name="expectedVersion" value="([0-9]+)"', page.text).group(1)
    return {'avatarCsrf': token, 'expectedVersion': version, 'cropX': '0', 'cropY': '500', 'zoom': '100'}


def sample_png():
    image = Image.new('RGB', (320, 160), 'red')
    image.paste('blue', (160, 0, 320, 160))
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text('Private', 'SYNTHETIC-METADATA')
    output = io.BytesIO()
    image.save(output, 'PNG', pnginfo=metadata)
    return output.getvalue()


def upload(client, values, content=None):
    return client.post('/account/avatar', data=values,
                       files={'avatar': ('sample.png', sample_png() if content is None else content, 'image/png')},
                       follow_redirects=False)


def remove_values(values):
    return {key: values[key] for key in ('avatarCsrf', 'expectedVersion')}


def test_owner_can_crop_and_remove_public_avatar_without_changing_old_profile_contract(client):
    before = client.get('/api/v1/users/qiao-bei').json()
    missing = client.get('/users/qiao-bei/avatar.png')
    assert missing.status_code == 404 and 'no-store' in missing.headers['cache-control']
    login(client, 'qiao.bei@outside.example')
    assert '/account/avatar' in client.get('/account/profile').text
    values = form_values(client)
    assert upload(client, values).status_code == 303
    avatar = client.get('/users/qiao-bei/avatar.png')
    assert avatar.status_code == 200 and avatar.headers['content-type'] == 'image/png'
    assert 'no-store' in avatar.headers['cache-control'] and avatar.headers['x-content-type-options'] == 'nosniff'
    with Image.open(io.BytesIO(avatar.content)) as image:
        assert image.size == (256, 256)
        assert image.getpixel((128, 128))[:3] == (255, 0, 0)
        assert 'Private' not in image.info
    assert '/users/qiao-bei/avatar.png' in client.get('/users/qiao-bei').text
    assert client.get('/api/v1/users/qiao-bei').json() == before
    newer = form_values(client)
    assert newer['expectedVersion'] == '1'
    assert client.post('/account/avatar/remove', data=remove_values(newer), follow_redirects=False).status_code == 303
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404
    assert form_values(client)['expectedVersion'] == '2'
    assert upload(client, values).status_code == 409
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404


def test_wrong_account_and_stale_form_cannot_change_another_avatar(client):
    login(client, 'qiao.bei@outside.example')
    qiao = form_values(client)
    assert upload(client, qiao).status_code == 303
    original = client.get('/users/qiao-bei/avatar.png').content
    stale = form_values(client)
    login(client, 'lin.an@campus.example')
    assert upload(client, stale).status_code == 403
    assert client.get('/users/lin-an/avatar.png').status_code == 404
    assert client.get('/users/qiao-bei/avatar.png').content == original
    assert client.post('/account/avatar/remove', data=remove_values(stale), follow_redirects=False).status_code == 403


def test_zoom_and_position_are_applied_on_server(client):
    login(client, 'qiao.bei@outside.example')
    values = {**form_values(client), 'cropX': '1000', 'zoom': '200'}
    assert upload(client, values).status_code == 303
    avatar = client.get('/users/qiao-bei/avatar.png')
    with Image.open(io.BytesIO(avatar.content)) as image:
        assert image.getpixel((128, 128))[:3] == (0, 0, 255)


def test_png_orientation_matches_browser_crop_and_metadata_is_removed(client):
    image = Image.new('RGB', (320, 160), 'red')
    image.paste('blue', (160, 0, 320, 160))
    exif = Image.Exif()
    exif[274] = 6
    data = io.BytesIO()
    image.save(data, 'PNG', exif=exif)
    login(client, 'qiao.bei@outside.example')
    values = {**form_values(client), 'cropX': '0', 'cropY': '1000'}
    assert upload(client, values, data.getvalue()).status_code == 303
    avatar = client.get('/users/qiao-bei/avatar.png')
    with Image.open(io.BytesIO(avatar.content)) as result:
        assert result.getpixel((128, 128))[:3] == (0, 0, 255)
        assert not result.getexif()


def test_session_revoked_during_decode_cannot_save_avatar(client, monkeypatch):
    import site_app.writes as writes
    login(client, 'qiao.bei@outside.example')
    values = form_values(client)
    original = writes.prepare_avatar
    path = client.app.state.settings.db_path
    def revoke_during_decode(*args):
        prepared = original(*args)
        with sqlite3.connect(path) as db:
            db.execute("DELETE FROM sessions WHERE forum_user_id='user-b'")
        return prepared
    monkeypatch.setattr(writes, 'prepare_avatar', revoke_during_decode)
    assert upload(client, values).status_code == 401
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404


def test_unverified_account_cannot_upload_but_can_remove_existing_avatar(client):
    login(client, 'qiao.bei@outside.example')
    assert upload(client, form_values(client)).status_code == 303
    values = form_values(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET email_verified=0 WHERE handle='qiao-bei'")
    assert upload(client, values).status_code == 403
    page = client.get('/account/avatar')
    assert '验证邮箱后' in page.text and 'data-avatar-form' not in page.text
    assert client.post('/account/avatar/remove', data=remove_values(values), follow_redirects=False).status_code == 303
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404


@pytest.mark.parametrize('change', [
    {'cropX': '-1'}, {'cropX': '1001'}, {'cropX': '1e3'},
    {'cropY': '1001'}, {'zoom': '99'}, {'zoom': '301'}, {'expectedVersion': '-1'},
])
def test_invalid_crop_or_version_does_not_replace_current_avatar(client, change):
    login(client, 'qiao.bei@outside.example')
    assert upload(client, form_values(client)).status_code == 303
    original = client.get('/users/qiao-bei/avatar.png').content
    result = upload(client, {**form_values(client), **change})
    assert result.status_code == 422
    assert client.get('/users/qiao-bei/avatar.png').content == original


def test_bad_image_large_upload_and_closed_account(client):
    assert upload(client, {'expectedVersion': '0'}).status_code == 401
    login(client, 'qiao.bei@outside.example')
    values = form_values(client)
    assert upload(client, values, b'<svg onload="alert(1)"></svg>').status_code == 422
    assert upload(client, values, b'x' * (2 * 1024 * 1024 + 1)).status_code == 413
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404
    assert upload(client, values).status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET closed=1 WHERE handle='qiao-bei'")
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404
    assert '/users/qiao-bei/avatar.png' not in client.get('/users/qiao-bei').text


def test_failed_upload_retains_valid_crop_settings(client):
    login(client, 'qiao.bei@outside.example')
    values = {**form_values(client), 'cropX': '800', 'cropY': '200', 'zoom': '225'}
    result = upload(client, values, b'not-a-png')
    assert result.status_code == 422
    for name in ('cropX', 'cropY', 'zoom'):
        assert re.search(fr'name="{name}"[^>]*value="{values[name]}"', result.text)
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404


def test_malformed_multipart_and_streamed_oversize_are_rejected(client):
    login(client, 'qiao.bei@outside.example')
    malformed = client.post('/account/avatar', content=b'not a multipart body',
                            headers={'content-type': 'multipart/form-data; boundary=boundary'})
    assert malformed.status_code == 422
    def chunks():
        for _ in range(35):
            yield b'x' * 65536
    too_large = client.post('/account/avatar', content=chunks(),
                            headers={'content-type': 'multipart/form-data; boundary=boundary'})
    assert too_large.status_code == 413
    assert client.get('/users/qiao-bei/avatar.png').status_code == 404


def test_remove_is_authenticated_and_limits_body_and_duplicate_fields(client):
    headers = {'content-type': 'application/x-www-form-urlencoded'}
    assert client.post('/account/avatar/remove', content=b'x' * 10000, headers=headers).status_code == 401
    login(client, 'qiao.bei@outside.example')
    assert upload(client, form_values(client)).status_code == 303
    original = client.get('/users/qiao-bei/avatar.png').content
    assert client.post('/account/avatar/remove', content=b'x' * 10000, headers=headers).status_code == 413
    assert client.post('/account/avatar/remove', content=b'avatarCsrf=x&expectedVersion=1&expectedVersion=2', headers=headers).status_code == 422
    assert client.get('/users/qiao-bei/avatar.png').content == original


def test_animated_png_and_too_small_image_are_rejected(client):
    login(client, 'qiao.bei@outside.example')
    values = form_values(client)
    animated = io.BytesIO()
    Image.new('RGB', (160, 160), 'red').save(animated, 'PNG', save_all=True,
        append_images=[Image.new('RGB', (160, 160), 'blue')], duration=100, loop=0)
    assert upload(client, values, animated.getvalue()).status_code == 422
    small = io.BytesIO()
    Image.new('RGB', (159, 160), 'red').save(small, 'PNG')
    assert upload(client, values, small.getvalue()).status_code == 422


def test_concurrent_old_version_submissions_only_one_succeeds(client):
    login(client, 'qiao.bei@outside.example')
    values = form_values(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: upload(client, values).status_code, range(2)))
    assert sorted(results) == [303, 409]
    assert form_values(client)['expectedVersion'] == '1'


def test_upgrade_is_repeatable_and_rejects_conflicting_avatar_table(client, tmp_path):
    path = client.app.state.settings.db_path
    login(client, 'qiao.bei@outside.example')
    assert upload(client, form_values(client)).status_code == 303
    original = client.get('/users/qiao-bei/avatar.png').content
    init_db(path)
    init_db(path)
    assert client.get('/users/qiao-bei/avatar.png').content == original
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
    conflicting = tmp_path / 'conflicting.sqlite'
    with sqlite3.connect(conflicting) as db:
        db.execute('CREATE TABLE user_avatars (sentinel TEXT)')
        db.execute("INSERT INTO user_avatars VALUES ('keep-me')")
    with pytest.raises(RuntimeError):
        init_db(conflicting)
    with sqlite3.connect(conflicting) as db:
        assert db.execute('SELECT sentinel FROM user_avatars').fetchall() == [('keep-me',)]
    old = tmp_path / 'old.sqlite'
    init_db(old)
    with sqlite3.connect(old) as db:
        db.execute('DROP TABLE user_avatars')
        db.execute("INSERT INTO meta(key,value) VALUES ('avatar-upgrade-fixture','keep')")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: init_db(old), range(2)))
    init_db(old)
    with sqlite3.connect(old) as db:
        assert db.execute("SELECT value FROM meta WHERE key='avatar-upgrade-fixture'").fetchone() == ('keep',)
        assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)


def test_conflicting_schema_literal_is_not_normalized_away(client, tmp_path):
    from site_app.avatar import AVATAR_DDL
    path = tmp_path / 'custom-check.sqlite'
    with sqlite3.connect(path) as db:
        db.execute(AVATAR_DDL.replace("'blob'", "'b lob'"))
    with pytest.raises(RuntimeError, match='incompatible user_avatars'):
        init_db(path)
    with sqlite3.connect(path) as db:
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name='user_avatars'").fetchone()[0]
        assert "'b lob'" in sql
