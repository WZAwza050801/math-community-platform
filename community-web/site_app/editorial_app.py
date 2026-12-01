"""Community entrypoint that can read a separately backed-up editorial store."""
import os
from pathlib import Path

from site_app.config import Settings
from site_app.main import create_app
from site_app.problem_editorial_store import get_article

app = create_app(Settings.from_env())
editorial_path = os.environ.get('PROBLEM_EDITORIAL_DB')
if editorial_path:
    editorial = Path(editorial_path).resolve(strict=True)
    app.state.lookup_editorial = lambda uid, statement: get_article(editorial, uid, statement)
