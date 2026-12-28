"""Export version-bound timeline metadata only. PyMuPDF is used offline, never by the web app."""
import argparse
from contextlib import closing
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3


def stamp(line, doc_id):
    found = re.fullmatch(r'arXiv:(\S+v\d+)\s+(?:\[[^]]+\]\s+)?(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})', line.strip())
    if not found or doc_id not in (found[1], re.sub(r'v\d+$', '', found[1])):
        raise ValueError(f'Unmatched version for {doc_id}')
    months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
    return found[1], date(int(found[4]), months.index(found[3]) + 1, int(found[2])).isoformat()


def build(archive, output):
    import pymupdf

    questions, comparisons = {}, {}
    with closing(sqlite3.connect(archive.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute('SELECT * FROM questions ORDER BY seq'):
            item = json.loads(row['details_json'])
            uid = row['uid']
            if (item['uid'], item['card'], item['release'], item['releaseHash'], item['sourceHash'], item['paper']) != (
                    uid, row['original_card'], row['release_version'], row['release_sha256'],
                    row['source_sha256'], row['paper_id']):
                raise ValueError(f'Unmatched archive record for {uid}')
            when = item['sourceDate']
            if not re.fullmatch(r'[0-9]{4}', when):
                date.fromisoformat(when)
            questions[uid] = dict(card=item['card'], version=item['release'], content=item['releaseHash'],
                                  source=item['sourceHash'], paper=item['paper'], scope=item['scope'],
                                  dated=when, released=datetime.fromisoformat(item['releaseDate']).date().isoformat())
        root = (archive.parent / '资料' / '论文').resolve(strict=True)
        for row in db.execute("""SELECT DISTINCT doc_id,local_file,sha256 FROM evidence JOIN documents USING(doc_id)
                               WHERE role='对照文献' ORDER BY doc_id"""):
            path = (archive.parent / row['local_file']).resolve(strict=True)
            path.relative_to(root)
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != row['sha256']:
                raise ValueError(f"Digest mismatch for {row['doc_id']}")
            with pymupdf.open(stream=data, filetype='pdf') as pdf:
                lines = [s for s in pdf[0].get_text().splitlines() if s.strip().startswith('arXiv:')]
            if len(lines) != 1:
                raise ValueError(f"Check version stamp for {row['doc_id']}")
            version, dated = stamp(lines[0], row['doc_id'])
            comparisons[row['doc_id']] = dict(version=version, dated=dated, digest=row['sha256'])
    with output.open('x', encoding='utf-8') as stream:
        json.dump(dict(questions=questions, comparisons=comparisons), stream, ensure_ascii=False, separators=(',', ':'))
    print(len(questions), 'questions,', len(comparisons), 'comparison documents')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.archive, args.output)
