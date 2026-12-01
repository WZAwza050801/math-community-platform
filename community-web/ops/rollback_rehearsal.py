"""Rehearse recovery and an old code version using disposable synthetic data only."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from ops.recovery_rehearsal import _backup, _digest, _login, _settings
from site_app.main import create_app

OLD_REVISION = 'f11716c'
BASELINE = Path(__file__).resolve().parents[2] / 'community-local-baseline'
PNG = Path(__file__).resolve().parents[1] / 'site_app' / 'demo_attachments' / 'synthetic-plot.png'
RESTRICTED_MARKER = 'ROLLBACK-PRIVATE-SYNTHETIC'

OLD_CHECK = r'''
import json, sys
from pathlib import Path
from fastapi.testclient import TestClient
from site_app.config import Settings
from site_app.main import create_app
import site_app

db, image_id, decision_id, restricted_id, restricted_number, quote_number = sys.argv[1:]
settings = Settings(env='test', db_path=Path(db), demo_fixtures=False,
                    session_secret='synthetic-rollback-only', public_origin='http://127.0.0.1:8000')
with TestClient(create_app(settings)) as client:
    login = client.post('/api/v1/auth/login', json={'email':'qiao.bei@outside.example','password':'fixture-password'})
    login.raise_for_status()
    reputation = client.get('/api/v1/me/reputation', headers={'Authorization':'Bearer '+login.json()['token']})
    reputation.raise_for_status()
    entry = next(item for item in reputation.json()['entries'] if item['decisionId'] == decision_id)
    page = client.get('/account/reputation')
    page.raise_for_status()
    image = client.get('/api/v1/attachments/'+image_id+'/content')
    problem = client.get('/api/v1/problems/Q-A')
    problem.raise_for_status()
    client.cookies.clear()
    restricted = client.get('/api/v1/discussions/102', params={'postNumber': restricted_number})
    restricted.raise_for_status()
    if not any(item['postNumber'] == int(restricted_number) for item in restricted.json()['posts']):
        raise RuntimeError('old API did not include the restricted synthetic post')
    quote = client.get('/api/v1/discussions/102', params={'postNumber': quote_number})
    quote.raise_for_status()
    quoted_post = next(item for item in quote.json()['posts'] if item['postNumber'] == int(quote_number))
    html = client.get('/discussions/102', params={'postNumber': restricted_number})
    html.raise_for_status()
    if 'id="post-' + restricted_number + '"' not in html.text:
        raise RuntimeError('old HTML did not include the restricted synthetic post')
    if not quoted_post.get('quoteRef') or quoted_post['quoteRef']['postNumber'] != int(restricted_number):
        raise RuntimeError('old API did not include the synthetic quote')
    restricted_file = client.get('/api/v1/attachments/'+restricted_id+'/content')
    marker = 'ROLLBACK-PRIVATE-SYNTHETIC'
    print(json.dumps({'old_module':site_app.__file__, 'image_hidden':image.status_code == 404,
                      'net_points':reputation.json()['netPoints'], 'original_points':entry['pointsDelta'],
                      'effective_field_missing':'effectivePointsDelta' not in entry,
                      'page_omits_adjusted_value':'复核后本条分值' not in page.text,
                      'page_displays_original':'分值 -3' in page.text,
                      'problem_status':problem.json()['overallStatus'],
                      'restricted_api_hidden':marker not in restricted.text,
                      'restricted_html_hidden':marker not in html.text,
                      'restricted_quote_hidden':not (quoted_post.get('quoteRef') or {}).get('excerpt'),
                      'restricted_attachment_hidden':restricted_file.status_code in (403,404)}))
'''


def _checked(response):
    response.raise_for_status()
    return response.json()


def _readiness(older: dict) -> dict:
    sample_checks = (not older['effective_field_missing'] and older['image_hidden'] and
                     all(older['restricted_' + key] for key in ('api_hidden', 'html_hidden', 'quote_hidden', 'attachment_hidden')))
    return {'legacy_sample_checks_passed': sample_checks, 'rollback_ready': False,
            'readiness_scope': 'synthetic_only_never_authorizes_rollback'}


def _old_version(root: Path, restored: Path, image_id: str, decision_id: str,
                 restricted_id: str, restricted_number: int, quote_number: int) -> dict:
    checkout = root / 'old-code'
    checkout.mkdir()
    archive = root / 'old-code.tar'
    revision = subprocess.run(['git', 'rev-parse', f'{OLD_REVISION}^{{commit}}'], cwd=BASELINE,
                              capture_output=True, text=True, check=True).stdout.strip()
    with archive.open('wb') as output:
        subprocess.run(['git', 'archive', '--format=tar', revision, 'community-web/site_app'],
                       cwd=BASELINE, stdout=output, check=True)
    with tarfile.open(archive, 'r') as bundle:
        bundle.extractall(path=checkout, filter='data')
    old_web = checkout / 'community-web'
    environment = dict(os.environ)
    environment.pop('PYTHONPATH', None)
    environment['PYTHONUTF8'] = '1'
    completed = subprocess.run([sys.executable, '-c', OLD_CHECK, str(restored), image_id, decision_id,
                                restricted_id, str(restricted_number), str(quote_number)],
        cwd=old_web, env=environment, capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
    result = json.loads(completed.stdout)
    if not Path(result['old_module']).resolve().is_relative_to(old_web.resolve()):
        raise RuntimeError('old version was not loaded from the disposable checkout')
    result['revision'] = revision
    return result


def _run(root: Path) -> dict:
    if not root.is_dir() or any(root.iterdir()):
        raise ValueError('rehearsal directory must be empty')
    start = time.monotonic()
    live, snapshot, restored = (root / name for name in ('live.sqlite', 'snapshot.sqlite', 'restored.sqlite'))
    with TestClient(create_app(_settings(live, True))) as source:
        reporter = _login(source, 'lin.an@campus.example')
        subject = _login(source, 'qiao.bei@outside.example')
        decider = _login(source, 's1@campus.example')
        reviewer = _login(source, 's2@campus.example')
        report = _checked(source.post('/api/v1/reports', headers=reporter, json={
            'topicId': 102, 'postNumber': 2, 'ruleCode': 'abuse', 'note': '合成恢复演练', 'intentId': 'rollback-report-01'}))
        decision = _checked(source.post('/api/v1/staff/decisions', headers=decider, json={
            'reportId': report['reportId'], 'action': 'uphold', 'pointsDelta': -3, 'reason': '合成扣分',
            'expectedVersion': 1, 'intentId': 'rollback-decision-01'}))
        appeal = _checked(source.post('/api/v1/me/appeals', headers=subject,
            json={'decisionId': decision['decisionId'], 'reason': '合成申诉'}))
        _checked(source.post(f"/api/v1/staff/appeals/{appeal['appealId']}/decisions", headers=reviewer, json={
            'outcome': 'adjust', 'adjustedPointsDelta': -1, 'reason': '合成复核', 'expectedVersion': 1,
            'intentId': 'rollback-adjust-01'}))
        image = _checked(source.post('/api/v1/me/attachment-drafts/rollback-image-stage',
            headers={**reporter, 'Content-Type': 'image/png'}, content=PNG.read_bytes()))['attachmentId']
        posted = _checked(source.post('/api/v1/discussions/102/replies', headers=reporter, json={
            'sourceMarkdown': '合成恢复图片回复', 'attachmentIds': [image], 'intentId': 'rollback-image-reply'}))
        number = posted['postNumber']
        image_url = f'/api/v1/attachments/{image}/content'
        initial_image = source.get(image_url)
        if initial_image.status_code != 200:
            raise RuntimeError('synthetic image was not public before the snapshot')
        initial_image_hash = hashlib.sha256(initial_image.content).hexdigest()
        restricted_id = _checked(source.post('/api/v1/me/attachment-drafts/rollback-restricted-stage',
            headers={**reporter, 'Content-Type': 'image/png'}, content=PNG.read_bytes()))['attachmentId']
        restricted_number = _checked(source.post('/api/v1/discussions/102/replies', headers=reporter, json={
            'sourceMarkdown': '公开 [replyview]' + RESTRICTED_MARKER + '[/replyview]',
            'attachmentIds': [restricted_id], 'intentId': 'rollback-restricted-reply'}))['postNumber']
        quote_number = _checked(source.post('/api/v1/discussions/102/replies', headers=reporter, json={
            'sourceMarkdown': '合成引用', 'intentId': 'rollback-restricted-quote',
            'quoteRef': {'topicId': 102, 'postNumber': restricted_number, 'excerpt': RESTRICTED_MARKER}}))['postNumber']
        source.cookies.clear()
        current_api = source.get('/api/v1/discussions/102', params={'postNumber': restricted_number})
        current_api.raise_for_status()
        if not any(item['postNumber'] == restricted_number for item in current_api.json()['posts']):
            raise RuntimeError('current API did not include the restricted synthetic post')
        current_html = source.get('/discussions/102', params={'postNumber': restricted_number})
        current_html.raise_for_status()
        if f'id="post-{restricted_number}"' not in current_html.text:
            raise RuntimeError('current HTML did not include the restricted synthetic post')
        current_quote = source.get('/api/v1/discussions/102', params={'postNumber': quote_number})
        current_quote.raise_for_status()
        quote_post = next(item for item in current_quote.json()['posts'] if item['postNumber'] == quote_number)
        if not quote_post.get('quoteRef') or quote_post['quoteRef']['postNumber'] != restricted_number:
            raise RuntimeError('current API did not include the synthetic quote')
        current_file = source.get(f'/api/v1/attachments/{restricted_id}/content')
        author_file = source.get(f'/api/v1/attachments/{restricted_id}/content', headers=reporter)
        if author_file.status_code != 200 or not author_file.content.startswith(b'\x89PNG\r\n\x1a\n'):
            raise RuntimeError(f'synthetic author could not read restricted attachment: status={author_file.status_code}, bytes={len(author_file.content)}')
        current_restricted = {
            'api_hidden': RESTRICTED_MARKER not in current_api.text,
            'html_hidden': RESTRICTED_MARKER not in current_html.text,
            'quote_hidden': not (quote_post.get('quoteRef') or {}).get('excerpt'),
            'attachment_hidden': current_file.status_code in (403, 404),
        }
        if not all(current_restricted.values()):
            raise RuntimeError('current version exposed synthetic restricted content')
        _backup(live, snapshot)
        snapshot_hash = _digest(snapshot)
        later = _checked(source.post('/api/v1/discussions/102/replies', headers=reporter,
            json={'sourceMarkdown': '快照后合成回复', 'intentId': 'rollback-later-reply'}))['postNumber']
        later_visible = _checked(source.get('/api/v1/discussions/102', params={'postNumber': later}))['targetState'] == 'visible'
        # Simulate a forum withdrawal on the isolated source; it happened after the backup.
        with sqlite3.connect(live) as conn:
            changed = conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (number,)).rowcount
            if changed != 1:
                raise RuntimeError('synthetic source post was not found')
        source_image_hidden = source.get(image_url).status_code == 404
        if not source_image_hidden:
            raise RuntimeError('synthetic source withdrawal did not take effect')
        _backup(snapshot, restored)
        hashes_match = snapshot_hash == _digest(restored)
        with sqlite3.connect(restored) as conn:
            integrity = conn.execute('PRAGMA integrity_check').fetchone()[0]
        with TestClient(create_app(_settings(restored, False))) as target:
            restored_image = target.get(image_url)
            snapshot_image_visible = restored_image.status_code == 200
            image_hash_matches = hashlib.sha256(restored_image.content).hexdigest() == initial_image_hash
            absent = _checked(target.get('/api/v1/discussions/102', params={'postNumber': later}))['targetState'] == 'missing'
            problem_status = _checked(target.get('/api/v1/problems/Q-A'))['overallStatus']
            source_problem = _checked(target.get('/api/v1/sources/source-01'))['problemUid']
            restored_user = _login(target, 'qiao.bei@outside.example')
            reputation = _checked(target.get('/api/v1/me/reputation', headers=restored_user))
            entry = next(item for item in reputation['entries'] if item['decisionId'] == decision['decisionId'])
            # A restore must not be served until post-snapshot withdrawals are reconciled.
            with sqlite3.connect(live) as live_conn, sqlite3.connect(restored) as restored_conn:
                current_state = live_conn.execute('SELECT state FROM posts WHERE topic_id=102 AND post_number=?', (number,)).fetchone()
                if current_state != ('withdrawn',):
                    raise RuntimeError('cannot reconcile synthetic withdrawal')
                changed = restored_conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=? AND state='published'", (number,)).rowcount
                if changed != 1:
                    raise RuntimeError('synthetic restore differs from expected snapshot')
            reconciled_hidden = target.get(image_url).status_code == 404
    older = _old_version(root, restored, image, decision['decisionId'], restricted_id, restricted_number, quote_number)
    return {
        'snapshot_sha256': snapshot_hash, 'snapshot_hash_matches_restored': hashes_match,
        'snapshot_integrity': integrity, 'problem_status': problem_status,
        'snapshot_image_visible': snapshot_image_visible, 'image_hash_matches': image_hash_matches,
        'source_image_hidden_after_snapshot': source_image_hidden, 'source_later_reply_visible': later_visible,
        'snapshot_loses_later_reply': absent,
        'snapshot_would_reexpose_withdrawn_image': source_image_hidden and snapshot_image_visible,
        'restored_source_problem': source_problem,
        'reconciled_image_hidden': reconciled_hidden, 'older_version_image_hidden': older['image_hidden'],
        'current_net_points': reputation['netPoints'], 'older_version_net_points': older['net_points'],
        'current_original_points': entry['pointsDelta'], 'older_version_original_points': older['original_points'],
        'current_effective_points': entry['effectivePointsDelta'],
        'older_version_effective_field_missing': older['effective_field_missing'],
        'older_version_page_omits_adjusted_value': older['page_omits_adjusted_value'],
        'older_version_page_displays_original': older['page_displays_original'],
        **{'current_restricted_' + key: value for key, value in current_restricted.items()},
        **{'older_restricted_' + key: older['restricted_' + key] for key in ('api_hidden', 'html_hidden', 'quote_hidden', 'attachment_hidden')},
        **_readiness(older),
        'older_code_revision': older['revision'], 'older_problem_status': older['problem_status'],
        'elapsed_seconds': round(time.monotonic() - start, 3), 'scope': 'disposable synthetic SQLite only',
    }


def run_rehearsal() -> dict:
    with tempfile.TemporaryDirectory(prefix='community-synthetic-rollback-') as directory:
        environment = {**os.environ, 'PYTHONUTF8': '1'}
        completed = subprocess.run([sys.executable, '-m', 'ops.rollback_rehearsal', '--internal-worker', directory],
                                   capture_output=True, text=True, encoding='utf-8', errors='replace',
                                   env=environment, check=True, timeout=120)
        return json.loads(completed.stdout)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--internal-worker':
        worker_root = Path(sys.argv[2]).resolve()
        if worker_root.parent != Path(tempfile.gettempdir()).resolve() or not worker_root.name.startswith('community-synthetic-rollback-'):
            raise SystemExit('invalid temporary directory')
        print(json.dumps(_run(worker_root), ensure_ascii=False))
    elif len(sys.argv) == 1:
        print(json.dumps(run_rehearsal(), ensure_ascii=False, indent=2))
    else:
        raise SystemExit('no arguments are supported')
