"""Exercise large synthetic redactions, not a production load benchmark."""
import json
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from site_app.reply_visibility import _redact_attachment_paths  # noqa: E402

files = [{'id': 'file-' + f'{i:032x}', 'name': f'private-{i}.pdf'} for i in range(10)]
repeated = ' '.join(f"公开 [{item['name']}](/api/v1/attachments/{item['id']}/content)" for item in files)
samples = {'long_text': '公开 ' + 'a' * 45000,
           'repeated_links': (repeated + ' ') * 45,
           'many_brackets': '[' * 44000 + f"[{files[0]['name']}](/api/v1/attachments/{files[0]['id']}/content)",
           'malformed_long_link': '[标签](' + 'a' * 10000 + (files[0]['id'] + ' ') * 900 + ')'}
for name, source in samples.items():
    start = perf_counter()
    output = _redact_attachment_paths(source, files)
    elapsed = (perf_counter() - start) * 1000
    assert all(item['id'] not in output and item['name'] not in output for item in files)
    print(json.dumps({'sample': name, 'characters': len(source), 'ms': round(elapsed, 2)}))
