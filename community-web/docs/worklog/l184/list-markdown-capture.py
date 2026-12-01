"""Capture a single guest-visible synthetic floor for an isolated App widget test."""
import json
import os
from pathlib import Path
from urllib.request import urlopen

root = (Path(os.environ['TEMP']) / 'community-l184-list-flutter-v1').resolve(strict=True)
assert root.parent == Path(os.environ['TEMP']).resolve()
with urlopen('http://127.0.0.1:18922/api/v1/discussions/102?postNumber=12') as response:
    payload = json.load(response)
payload['posts'] = [post for post in payload['posts'] if post['postNumber'] == 12]
assert len(payload['posts']) == 1
assert 'LIST-SECRET-LISTchromium1100' not in json.dumps(payload, ensure_ascii=False)
with (root / 'list-fixture-final.json').open('x', encoding='utf-8') as output:
    json.dump(payload, output, ensure_ascii=False)
print('captured guest-visible synthetic floor 12')
