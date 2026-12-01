import time
import urllib.error
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
IDS = ['math/9712217', 'math/9902163', 'math/0011268', 'math/0404454',
       '0809.1636', '1502.03367', 'math/9806079', 'math/0512352']

for aid in IDS:
    for host in ['export.arxiv.org/e-print', 'arxiv.org/src']:
        url = f'https://{host}/{aid}'
        t = time.time()
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                       timeout=30)
            b = r.read()
            print(f'{aid:<14} {host:<24} {r.status} {len(b):>8}B '
                  f'{time.time()-t:.1f}s', flush=True)
        except urllib.error.HTTPError as e:
            print(f'{aid:<14} {host:<24} HTTP {e.code}  '
                  f'{time.time()-t:.1f}s', flush=True)
        except Exception as e:
            print(f'{aid:<14} {host:<24} {type(e).__name__} '
                  f'{time.time()-t:.1f}s', flush=True)
        time.sleep(1.2)
print('PROBE DONE', flush=True)
