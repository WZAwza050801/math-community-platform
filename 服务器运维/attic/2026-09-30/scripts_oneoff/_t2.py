import json, urllib.request, urllib.error
u = "https://opencitations.net/index/api/v2/citations/doi:10.1090/jams/977"
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with op.open(u, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8"))
    print("OK", len(d))
except Exception as e:
    print("ERR", type(e).__name__, str(e)[:200])
