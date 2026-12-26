"""Export the reading associations only, never the full archive or its documents."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from site_app.problem_editorial_store import digest
from site_app.trial_editions import content_digest


def build(archive, output):
    questions = {}
    with closing(sqlite3.connect(archive.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute('SELECT * FROM questions ORDER BY seq'):
            uid = row['uid']
            if (row['source_sha256'] != digest(row['source_statement'])
                    or row['release_sha256'] != content_digest(row['release_title'], row['release_body'])):
                raise ValueError(f'Archive version mismatch for {uid}')
            notes = dict(db.execute('SELECT skill,notes FROM prerequisites WHERE uid=?', (uid,)))
            skills = json.loads(row['details_json'])['skills']
            if not notes or sorted(notes) != sorted(s['name'] for s in skills) or not all(notes.values()):
                raise ValueError(f'Incomplete reading associations for {uid}')
            questions[uid] = {
                'version': row['release_version'], 'content_sha': row['release_sha256'],
                'source_sha': row['source_sha256'], 'rep_card': row['original_card'],
                'title': row['title'], 'field': row['field'], 'topic': row['topic'], 'locator': row['locator'],
                'skills': [dict(name=s['name'], domain=s.get('domain'), use=s.get('applies_to'),
                                mastery=s.get('mastery'), supplement=s.get('missing_aspect'),
                                notes=notes[s['name']]) for s in skills],
            }
    if not questions:
        raise ValueError('Empty archive')
    output.write_text(json.dumps(questions, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(len(questions), 'questions,', sum(len(q['skills']) for q in questions.values()), 'associations')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.archive, args.output)
