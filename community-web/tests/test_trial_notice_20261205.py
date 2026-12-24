"""Trial notices appear to visitors and members only in the trial instance."""

from test_campus_trial_access import trial


def test_trial_notice_is_visible_before_and_after_login(trial):
    client, _ = trial
    for path in ('/register', '/login'):
        response = client.get(path)
        assert response.status_code == 200
        assert '内部测试版' in response.text
        assert '内测试读稿' in response.text
        assert '尚未经领域专家审定' in response.text
        assert '联系站务' in response.text
    assert '请使用本站专用密码' in client.get('/register').text

    client.cookies.set('session', 'external-session')
    response = client.get('/problems')
    assert response.status_code == 200
    assert '内部测试版' in response.text
    assert '内测试读稿' in response.text
    assert '尚未经领域专家审定' in response.text
    assert '报告题目错误' in response.text


def test_notice_does_not_appear_when_trial_mode_is_off(trial):
    client, _ = trial
    client.app.state.campus_trial_members = False
    response = client.get('/register')
    assert response.status_code == 200
    assert '内部测试版' not in response.text
