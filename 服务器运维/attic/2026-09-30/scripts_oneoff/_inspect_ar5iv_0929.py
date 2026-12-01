import re
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
url = 'https://ar5iv.labs.arxiv.org/html/math/9712217'
r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40)
html = r.read().decode('utf-8', 'replace')
print('len:', len(html))
print('--- first 700 chars ---')
print(html[:700])
print('--- title tag ---')
m = re.search(r'<title>(.*?)</title>', html, re.S)
print(m.group(1)[:200] if m else '(none)')
# crude text extraction to see what a pipeline would get
txt = re.sub(r'<script.*?</script>', ' ', html, flags=re.S)
txt = re.sub(r'<style.*?</style>', ' ', txt, flags=re.S)
txt = re.sub(r'<[^>]+>', ' ', txt)
txt = re.sub(r'\s+', ' ', txt).strip()
print('--- crude text length:', len(txt))
print('--- crude text first 500 ---')
print(txt[:500])
