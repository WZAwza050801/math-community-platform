"""Serve the prepared demonstration on this computer only, with local TLS."""
import json
import os
from pathlib import Path
import sys

import uvicorn

active = Path(sys.argv[1]).resolve(strict=True)
if active.name != 'active' or active.parent.name != 'L184-tuesday-demo':
    raise SystemExit('Expected the dedicated L184-tuesday-demo/active directory')
private = json.loads((active / 'local-credentials.json').read_text(encoding='utf-8'))
os.environ.update({
    'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'PROBLEM_RESEARCH_ACCESS': 'campus',
    'COMMUNITY_DB': str(active / 'site.sqlite'), 'PROBLEM_EDITORIAL_DB': str(active / 'editorial.sqlite'),
    'PROBLEM_METADATA_DB': str(active / 'metadata.sqlite'), 'PROBLEM_REVIEW_DB': str(active / 'reviews.sqlite'),
    'SESSION_SECRET': private['session_secret'], 'PUBLIC_ORIGIN': 'https://127.0.0.1:18965',
})
for key in ('PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB', 'PILOT_SMTP_HOST', 'PILOT_SMTP_FROM',
            'PILOT_SMTP_AUTHORIZATION', 'PILOT_EMAIL_DOMAINS'):
    os.environ.pop(key, None)

from site_app.internal_archive import app

uvicorn.run(app, host='127.0.0.1', port=18965, ssl_keyfile=str(active / 'localhost-key.pem'),
            ssl_certfile=str(active / 'localhost-cert.pem'), proxy_headers=False, access_log=False)
