"""Demonstrate A0 gaps in the separate prototype using a new temporary database."""
import json
import os
from pathlib import Path
import sys
import tempfile

project = Path(__file__).resolve().parents[3]
repo = project / 'ai_math_recommend'
tmp = Path(tempfile.mkdtemp(prefix='community-a0-boundary-'))
os.environ['DATABASE_URL'] = 'sqlite:///' + (tmp / 'isolated.sqlite').as_posix()
for path in (repo / 'apps/api', repo / 'packages/domain/src', repo / 'packages/ranking/src'):
    sys.path.insert(0, str(path))

from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as client:
    imported = client.post('/api/admin/import_gold_set')
    assert imported.status_code == 200
    card = client.get('/api/cards/OP-000001')
    draws = client.get('/api/draw?n=3')
    review = client.post('/api/cards/OP-000001/reviews',
                         json={'reviewer': 'human:synthetic-demo', 'decision': 'needs_changes',
                               'notes': '隔离验收：仅验证身份边界，不代表人工数学审核。'})
    assert card.status_code == draws.status_code == review.status_code == 200
    assert card.json()['publication']['lifecycle_state'] == 'scored'
    assert len(draws.json()['draws']) > 0
    assert review.json()['review']['reviewer'] == 'human:synthetic-demo'
    print(json.dumps({'anonymous_import': imported.status_code, 'imported_cards': imported.json()['imported'],
                      'anonymous_scored_detail': card.status_code, 'anonymous_draw': draws.status_code,
                      'anonymous_review_with_claimed_identity': review.status_code,
                      'isolated_database': str(tmp / 'isolated.sqlite')}, ensure_ascii=False))
