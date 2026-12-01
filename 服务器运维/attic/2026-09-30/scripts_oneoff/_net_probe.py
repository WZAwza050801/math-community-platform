import urllib.request, socket
socket.setdefaulttimeout(8)
for h in ["https://open.bigmodel.cn", "https://export.arxiv.org", "https://arxiv.org", "https://ar5iv.labs.arxiv.org"]:
    try:
        r = urllib.request.urlopen(h)
        print(h, "->", r.status)
    except Exception as e:
        print(h, "-> FAIL:", type(e).__name__, str(e)[:60])
