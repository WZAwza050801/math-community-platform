"""Exercise the demo's snapshot gate without creating databases or accounts."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import uvicorn

script = Path(__file__).with_name('frozen-demo-v6.py')
spec = importlib.util.spec_from_file_location('frozen_demo_v6', script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    module.SNAPSHOT = root
    module.FROZEN = root / 'community-web'
    source = module.FROZEN / 'site_app' / 'main.py'
    source.parent.mkdir(parents=True)
    source.write_text('original', encoding='utf-8')
    (root / 'manifest-before.json').write_text(json.dumps({
        'community-web/site_app/main.py': module.hashes(module.FROZEN)['site_app/main.py']}), encoding='utf-8')
    for result in (None, {'exit_code': 1, 'snapshot_unchanged': True},
                   {'exit_code': 0, 'snapshot_unchanged': False}):
        if result is not None:
            (root / 'result-rerun.json').write_text(json.dumps(result), encoding='utf-8')
        try:
            module.verified_snapshot()
        except RuntimeError:
            pass
        else:
            raise AssertionError('Incomplete or failed test result accepted')
    (root / 'result-rerun.json').write_text(json.dumps({'exit_code': 0, 'snapshot_unchanged': True}), encoding='utf-8')
    assert 'main.py' in module.verified_snapshot()
    source.write_text('modified', encoding='utf-8')
    try:
        module.verified_snapshot()
    except RuntimeError:
        pass
    else:
        raise AssertionError('Modified code accepted')
print('Snapshot gate: pending, failed, changed and successful cases passed')

with tempfile.TemporaryDirectory() as temp:
    target = Path(temp)
    module.TARGET = target
    code = target / 'code' / 'site_app'
    code.mkdir(parents=True)
    (code / '__init__.py').write_text('', encoding='utf-8')
    (code / 'internal_archive.py').write_text('app = object()', encoding='utf-8')
    (target / 'code-sha256.json').write_text(json.dumps(module.hashes(code)), encoding='utf-8')
    (target / 'local-credentials.json').write_text(json.dumps({'session_secret': 'synthetic'}), encoding='utf-8')
    module.check_runtime = lambda: None
    os.environ.update({'PILOT_SMTP_HOST': 'synthetic', 'PROBLEM_BODY_AUDIT_DB': 'synthetic',
                       'EDITORIAL_API_KEY': 'synthetic'})
    captured = {}
    uvicorn.run = lambda app, **kwargs: captured.update(kwargs)
    module.serve()
    assert (captured['host'], captured['port']) == ('127.0.0.5', 18969)
    assert 'PILOT_SMTP_HOST' not in os.environ and 'EDITORIAL_API_KEY' not in os.environ
    assert 'PROBLEM_BODY_AUDIT_DB' not in os.environ
    assert os.environ['PROBLEM_RESEARCH_ROLE_GUARD'] == '1'
    assert os.environ['PUBLIC_RESEARCH_EXPERIMENT'] == '1'
    assert os.environ['PUBLIC_RESEARCH_PORT'] == '18970'
    assert os.environ['PUBLIC_RESEARCH_CA_FILE'] == str(target / 'prototype-cert.pem')
    assert os.environ['COMMUNITY_DB'] == str(target / 'site.sqlite')
    (code / 'internal_archive.py').write_text('app = None', encoding='utf-8')
    try:
        module.serve()
    except RuntimeError:
        pass
    else:
        raise AssertionError('Modified demo code accepted')
print('Serve configuration: loopback, environment isolation and code tampering checks passed')
