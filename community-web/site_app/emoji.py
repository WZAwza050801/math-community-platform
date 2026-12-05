"""Stable emoji IDs shared by the editor, renderer and older clients."""
import json
import re
from pathlib import Path

_MANIFEST_PATH = Path(__file__).parent / 'static' / 'emoji' / 'manifest.json'
_manifest = json.loads(_MANIFEST_PATH.read_text(encoding='utf-8'))
EMOJI = {}
for group in _manifest['groups']:
    for item in group['items']:
        if (not re.fullmatch(r'[a-z0-9-]{1,80}', item['id']) or item['id'] in EMOJI or
                not re.fullmatch(r'[a-z0-9-]+\.(?:png|webp|gif)', item['file'])):
            raise ValueError('Invalid emoji manifest')
        # W8-07：每个素材文件必须逐条登记许可、来源与作者，缺一项就拒绝启动。
        for field in ('license', 'source', 'author', 'alt', 'name'):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f'Emoji manifest missing {field}: {item.get("id")}')
        if item['license'] not in {'CC0-1.0', 'CC-BY-4.0'}:
            raise ValueError(f'Unsupported emoji license: {item["license"]}')
        EMOJI[item['id']] = {**item, 'groupName': group['name']}

# 编辑器署名行：许可总称 + 首个素材来源，逐文件明细保存在 manifest 与台账里。
EMOJI_CREDIT = _manifest.get('credit', '')
EMOJI_LICENSE = _manifest.get('license', '')
EMOJI_LICENSE_URL = _manifest.get('licenseUrl', '')
