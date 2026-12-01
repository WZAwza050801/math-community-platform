"""Bounded, synthetic parser samples; not a production performance benchmark."""
import json
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from site_app.textutil import parse_blocks  # noqa: E402

marker = ':emoji[compass-cat-wave]:'
samples = {
    'long_url': 'https://example.org/' + 'a' * 45000 + marker,
    'many_urls': ('https://example.org/a ' * 255) + marker,
    'over_limit': ('https://example.org/a ' * 257) + marker,
    'many_markers': ('段落 ' + marker + ' ') * 1000,
    'many_url_markers': ('https://x.y/' + marker + ' ') * 1200,
}
for name, source in samples.items():
    start = perf_counter()
    blocks = parse_blocks(source)
    elapsed = (perf_counter() - start) * 1000
    print(json.dumps({'sample': name, 'characters': len(source), 'blocks': len(blocks), 'ms': round(elapsed, 2)}))
