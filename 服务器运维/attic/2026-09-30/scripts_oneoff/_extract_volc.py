# _extract_volc.py - pull readable strings around volcano keywords from leveldb (redacted)
import re, sys

files = [
    r"C:/Users/31168/AppData/Roaming/CherryStudio/Local Storage/leveldb/012721.ldb",
    r"C:/Users/31168/AppData/Roaming/CherryStudio/IndexedDB/file__0.indexeddb.leveldb/006352.ldb",
    r"C:/Users/31168/AppData/Roaming/CherryStudio/IndexedDB/file__0.indexeddb.leveldb/006354.ldb",
]
KEY = re.compile(r"(volc|方舟|豆包|doubao|ark)", re.I)
REDACT = re.compile(r"[A-Za-z0-9_\-]{24,}")

for fp in files:
    try:
        data = open(fp, "rb").read().decode("utf-8", errors="ignore")
    except OSError as e:
        print(fp, "ERR", e)
        continue
    print("=====", fp.split("/")[-1])
    seen = set()
    for m in KEY.finditer(data):
        s = max(0, m.start() - 120)
        chunk = data[s:m.end() + 160]
        # keep mostly-printable chunks only
        printable = sum(c.isprintable() for c in chunk) / len(chunk)
        if printable < 0.7:
            continue
        chunk = REDACT.sub("<REDACTED>", chunk).replace("\n", " ")[:260]
        if chunk not in seen:
            seen.add(chunk)
            print(" ...", chunk)
        if len(seen) > 8:
            break
