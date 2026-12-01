"""Start only the dedicated frozen local demonstration on 127.0.0.2."""
import hashlib
import json
import os
from pathlib import Path
import sys

import uvicorn


def main():
    expected = (Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v1').resolve(strict=True)
    if len(sys.argv) != 2 or Path(sys.argv[1]).resolve(strict=True) != expected:
        raise RuntimeError('Expected the dedicated guarded demo directory')
    code = expected / 'code'
    source = code / 'site_app'
    manifest = json.loads((expected / 'code-sha256.json').read_text(encoding='utf-8'))
    current = {str(path.relative_to(source)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
               for path in sorted(source.rglob('*')) if path.is_file() and '__pycache__' not in path.parts
               and path.suffix != '.pyc'}
    if current != manifest:
        raise RuntimeError('Frozen demo code changed; refusing to start')
    private = json.loads((expected / 'local-credentials.json').read_text(encoding='utf-8'))
    for key in list(os.environ):
        if key.startswith(('PILOT_', 'PROBLEM_')):
            os.environ.pop(key, None)
    os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'PROBLEM_RESEARCH_ACCESS': 'campus',
        'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'COMMUNITY_DB': str(expected / 'site.sqlite'),
        'PROBLEM_EDITORIAL_DB': str(expected / 'editorial.sqlite'), 'PROBLEM_METADATA_DB': str(expected / 'metadata.sqlite'),
        'PROBLEM_REVIEW_DB': str(expected / 'reviews.sqlite'), 'SESSION_SECRET': private['session_secret'],
        'PUBLIC_ORIGIN': 'https://127.0.0.2:18966'})
    sys.path.insert(0, str(code))
    from site_app.internal_archive import app
    uvicorn.run(app, host='127.0.0.2', port=18966, ssl_certfile=str(expected / 'localhost-cert.pem'),
                ssl_keyfile=str(expected / 'localhost-key.pem'), proxy_headers=False, access_log=False, log_level='warning')


if __name__ == '__main__':
    main()
