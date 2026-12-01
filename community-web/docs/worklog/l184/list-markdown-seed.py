"""Create a new isolated demo database for Markdown list verification."""
import os
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-list-markdown-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='list-markdown-isolated-fixture')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()):
    pass
print(path)
