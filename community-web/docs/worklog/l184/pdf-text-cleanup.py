"""Discard only unconsumed synthetic samples from this card's isolated fixture."""
import json
import os
import re
import sqlite3
from pathlib import Path
from urllib.request import Request, urlopen

path = (Path(os.environ['TEMP']) / 'community-l184-pdf-text-v1.sqlite').resolve(strict=True)
assert path.parent == Path(os.environ['TEMP']).resolve()
with sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True) as db:
    ids = [row[0] for row in db.execute("SELECT id FROM attachment_uploads WHERE actor_id='user-b' "
        "AND name='community-l184-pdf-preview-multipage-v2.pdf' AND content IS NOT NULL AND consumed_topic IS NULL")]
base = 'http://127.0.0.1:18924'
request = Request(base + '/api/v1/auth/login', data=json.dumps({'email': 'qiao.bei@outside.example',
    'password': 'fixture-password'}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
with urlopen(request) as result:
    token = json.load(result)['token']
for attachment_id in ids:
    assert re.fullmatch(r'file-[a-f0-9]{32}', attachment_id)
    with urlopen(Request(base + '/api/v1/me/file-drafts/' + attachment_id,
                         headers={'Authorization': 'Bearer ' + token}, method='DELETE')) as result:
        assert result.status == 200
print(f'discarded {len(ids)} isolated synthetic staged samples')
