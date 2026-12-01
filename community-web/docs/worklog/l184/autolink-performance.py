"""Bounded local parser samples; not a load or service benchmark."""
import json
import subprocess
import sys


def worker(case):
    import time
    from site_app.textutil import parse_blocks

    samples = {
        'long_url': 'https://example.org/' + 'a' * 49000,
        'many_schemes': ('http:// ' * 6000)[:50000],
        'many_colons': ('http: ' * 8000)[:50000],
        'mixed_case_schemes': ('HtTp:// ' * 6000)[:50000],
        'unicode_before_domain': ('😡' * 12000) + '.com',
        'mixed': ('https://example.org/a_(b)，下一步 ' * 2000)[:50000],
    }
    source = samples[case]
    started = time.perf_counter()
    blocks = parse_blocks(source)
    print(json.dumps({'case': case, 'characters': len(source),
                      'elapsedMs': round((time.perf_counter() - started) * 1000, 2),
                      'blocks': len(blocks)}))


if __name__ == '__main__':
    if len(sys.argv) == 2:
        worker(sys.argv[1])
    else:
        for name in ('long_url', 'many_schemes', 'many_colons', 'mixed_case_schemes', 'unicode_before_domain', 'mixed'):
            try:
                result = subprocess.run([sys.executable, __file__, name], capture_output=True,
                                        text=True, encoding='utf-8', timeout=8, check=True)
                print(result.stdout.strip())
            except subprocess.TimeoutExpired:
                print(json.dumps({'case': name, 'timeoutSeconds': 8}))
