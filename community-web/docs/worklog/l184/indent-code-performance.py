from time import perf_counter

from site_app.textutil import parse_blocks

for count in (300, 1000, 2500):
    source = ('    code\n\ntext\n\n' * count)[:50000]
    start = perf_counter()
    blocks = parse_blocks(source)
    elapsed = (perf_counter() - start) * 1000
    print(f'{count} repetitions, {len(source)} characters, {len(blocks)} blocks: {elapsed:.2f} ms')
