"""Stable emoji IDs shared by the editor, renderer and older clients."""
import json
import re
from pathlib import Path

_manifest = json.loads((Path(__file__).parent / 'static' / 'emoji' / 'manifest.json').read_text(encoding='utf-8'))
EMOJI = {}
for group in _manifest['groups']:
    for item in group['items']:
        if (not re.fullmatch(r'[a-z0-9-]{1,80}', item['id']) or item['id'] in EMOJI or
                not re.fullmatch(r'[a-z0-9-]+\.(?:png|webp|gif)', item['file'])):
            raise ValueError('Invalid emoji manifest')
        EMOJI[item['id']] = {**item, 'groupName': group['name']}
