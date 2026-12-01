"""Check local parsing cost on bounded editor inputs; not a benchmark promise."""
from time import perf_counter

from site_app.textutil import parse_blocks

tick = chr(96)
samples = {
    'ordinary': (r'中文说明和推导 \(x+1\)' + '\n\n') * 1200,
    'unmatched_inline': (tick + 'a' * 10 + '\n\n') * 3000,
    'mixed_tick_runs': ''.join(tick * (n % 90 + 1) + 'x' for n in range(1000))[:50000],
    'distinct_unclosed_runs': ''.join(tick * n + 'x' for n in range(1, 315))[:50000],
    'open_fence': tick * 3 + 'tex\n' + ('x' * 100 + '\n') * 490,
}
for name, source in samples.items():
    start = perf_counter()
    blocks = parse_blocks(source)
    print(name, len(source), round(perf_counter() - start, 3), len(blocks), flush=True)
