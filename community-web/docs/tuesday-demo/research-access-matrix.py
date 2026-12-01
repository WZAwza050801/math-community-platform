"""Inspect the existing loopback demo with test sessions; output no content or credentials.

Login creates a test session and the script logs out only that new session. It
does not modify research records, reviews, posts, roles or the server database.
"""
from contextlib import ExitStack
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import platform
import re

import httpx

BASE = 'https://127.0.0.1:18965'
UID = 'op-2026-001622'
CREDS = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo/active/local-credentials.json'
OUT = Path(__file__).with_suffix('.json')


def normalized(value):
    return ' '.join(value.split())


def body_text(response):
    if 'text/html' in response.headers.get('content-type', ''):
        return normalized(html.unescape(re.sub(r'<[^>]*>', ' ', response.text)))
    if 'application/json' in response.headers.get('content-type', ''):
        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, list):
                for item in value:
                    yield from strings(item)
            elif isinstance(value, dict):
                for item in value.values():
                    yield from strings(item)
        try:
            return normalized(' '.join(strings(response.json())))
        except ValueError:
            return ''
    return normalized(response.text)


def login(stack, account, password):
    client = stack.enter_context(httpx.Client(verify=False, trust_env=False, follow_redirects=False, timeout=30))
    response = client.post(BASE + '/api/v1/auth/login', json={'email': account + '@example.invalid',
                                                               'password': password})
    if response.status_code != 200:
        raise RuntimeError(f'{account}: test login returned {response.status_code}')
    def logout():
        response = client.post(BASE + '/api/v1/auth/logout')
        if response.status_code != 200 or client.get(BASE + '/api/v1/problems/' + UID).status_code != 401:
            raise RuntimeError(f'{account}: test session could not be revoked')
    stack.callback(logout)
    return client


def main():
    secret = json.loads(CREDS.read_text(encoding='utf-8'))['password']
    with ExitStack() as stack:
        clients = {'guest': stack.enter_context(httpx.Client(verify=False, trust_env=False,
                                                               follow_redirects=False, timeout=30))}
        for role, account in [('member', 'demo-reader'), ('reviewer', 'demo-reviewer'), ('staff', 'demo-staff')]:
            clients[role] = login(stack, account, secret)
        authorized = clients['reviewer'].get(BASE + '/api/v1/problems/' + UID)
        if authorized.status_code != 200:
            raise RuntimeError('reference card is unavailable to the test reviewer')
        card = authorized.json()
        title, statement = card.get('title', ''), card.get('statement', '')
        if not title or not statement:
            raise RuntimeError('reference card lacks the markers required for this check')
        draft_page = clients['reviewer'].get(BASE + '/internal/editorial/' + UID)
        draft_match = re.search(r'<div\b[^>]*data-problem-statement-source[^>]*>(.*?)</div>',
                                draft_page.text, re.IGNORECASE | re.DOTALL)
        if draft_page.status_code != 200 or not draft_match:
            raise RuntimeError('reference draft is unavailable for a content comparison')
        draft = normalized(html.unescape(re.sub(r'<[^>]*>', ' ', draft_match.group(1))))
        if len(draft) < 32:
            raise RuntimeError('reference draft is too short for a meaningful comparison')
        source_ids = [source['id'] for source in card.get('sources', []) if source.get('id')]
        endpoints = [
            ('problem_page', '/problems/' + UID),
            ('problem_api', '/api/v1/problems/' + UID),
            ('problem_list_api', '/api/v1/problems?limit=3'),
            ('search_page', '/search?q=' + UID + '&scope=problem'),
            ('search_api', '/api/v1/search?q=' + UID + '&scope=problem'),
            ('internal_index', '/internal/problem-index?q=' + UID),
            ('editorial_draft', '/internal/editorial/' + UID),
            ('related_cards', '/internal/cards?canonical=' + UID),
            ('discussion_api', '/api/v1/discussions/2'),
            ('home_page', '/'),
        ]
        if source_ids:
            endpoints.extend([('source_page', '/sources/' + source_ids[0]),
                              ('source_api', '/api/v1/sources/' + source_ids[0])])
        observations = {}
        for role, client in clients.items():
            observations[role] = {}
            for label, path in endpoints:
                response = client.get(BASE + path)
                body = body_text(response)
                observations[role][label] = {
                    'status': response.status_code,
                    'contains_reference_title': normalized(title) in body,
                    'contains_reference_statement': normalized(statement) in body,
                    'contains_review_draft': draft in body,
                    'cache_control': response.headers.get('cache-control', ''),
                }
        result = {'checked_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'environment': 'local L184 v53 HTTPS demo; running process may predate current source',
                  'python': platform.python_version(), 'candidate_uid': UID,
                  'candidate_is_approved_for_publication': False, 'observations': observations}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
