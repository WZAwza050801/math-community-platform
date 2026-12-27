"""Fetch public arXiv metadata on Windows and stream it only to the pinned campus host."""
from datetime import datetime
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen

URL = ('https://export.arxiv.org/api/query?search_query=cat%3Amath.%2A'
       '&start=0&max_results=80&sortBy=submittedDate&sortOrder=descending')
REMOTE = ('cd "$HOME/math-research-platform" && '
          'flock -w 30 deploy/campus-sync.lock '
          'sh -ec \'cd deploy/current/community-web && '
          'exec .venv/bin/python -B -m scripts.campus_edition "$HOME/math-research-platform/data/staging/campus/index.sqlite"\'')
LOG = Path(__file__).resolve().parents[1]/'var'/'campus-news-sync.log'


def main():
    with urlopen(Request(URL,headers={'User-Agent':'MathCommunityNews/1.0'}),timeout=45) as response:
        data = response.read(2_000_001)
    if len(data)>2_000_000 or not data.startswith(b'<?xml'):
        raise ValueError('Invalid feed response')
    result = subprocess.run(['ssh.exe','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=12',
                             'mathesis-staging',REMOTE],input=data,capture_output=True,check=True,timeout=90,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout.decode('utf8').strip().splitlines()[-1]


if __name__=='__main__':
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open('a',encoding='utf8') as log:
        try:
            status=main()
        except Exception as exc:
            print(datetime.now().isoformat(),type(exc).__name__,file=log)
            raise
        print(datetime.now().isoformat(),status,file=log)
        print(status)
