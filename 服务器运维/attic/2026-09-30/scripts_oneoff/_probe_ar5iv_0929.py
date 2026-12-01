import time
import urllib.error
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
IDS = ['math/9712217', 'math/9902163', 'math/0011268', 'math/0512352']

for aid in IDS:
    url = f'https://ar5iv.labs.arxiv.org/html/{aid}'
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                   timeout=40)
        b = r.read()
        txt = b.decode('utf-8', 'replace')
        print(f'{aid:<14} ar5iv {r.status} {len(b):>8}B  '
              f'textlen~{len(txt)} {time.time()-t:.1f}s', flush=True)
    except urllib.error.HTTPError as e:
        print(f'{aid:<14} ar5iv HTTP {e.code}  {time.time()-t:.1f}s', flush=True)
    except Exception as e:
        print(f'{aid:<14} ar5iv {type(e).__name__} {time.time()-t:.1f}s', flush=True)
    time.sleep(1.5)
print('AR5IV PROBE DONE', flush=True)
