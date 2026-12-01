"""Create an isolated demo database without touching any existing database."""
import os
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-pdf-text-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='pdf-text-isolated-fixture')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()):
    pass
print(path)
