"""Fixed local table parser samples; not an online or concurrent benchmark."""
from time import perf_counter

from site_app.textutil import parse_blocks, render_blocks

header = '| ' + ' | '.join(f'C{column}' for column in range(30)) + ' |\n'
divider = '| ' + ' | '.join('---' for _ in range(30)) + ' |\n'
row = '| ' + ' | '.join('x' for _ in range(30)) + ' |\n'
samples = {
    'mixed': '中文 \\(x+1\\)\n\n' + header + divider + row * 100,
    'bounded': header + divider + row * 250,
    'fallback': header + divider + row * 300,
    'non_table_pipes': ('a|b\n--|--|--\n' * 2500)[:50000],
}
for name, source in samples.items():
    start = perf_counter()
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    print(name, len(source), len(blocks), len(html), round(perf_counter() - start, 3), flush=True)
