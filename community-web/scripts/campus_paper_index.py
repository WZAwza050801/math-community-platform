"""Build the private campus paper index without distributing PDF or TeX files."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

from site_app.problem_editorial_store import digest
from site_app.trial_editions import content_digest


def build(archive, output):
    with closing(sqlite3.connect(archive.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute('SELECT * FROM questions'):
            if (digest(row['source_statement']) != row['source_sha256']
                    or content_digest(row['release_title'], row['release_body']) != row['release_sha256']):
                raise ValueError(f"Version mismatch: {row['uid']}")
        with closing(sqlite3.connect(':memory:', uri=True)) as index:
            index.execute("ATTACH DATABASE ? AS src", (archive.resolve().as_uri() + '?mode=ro',))
            index.executescript("""
                CREATE TABLE questions AS SELECT uid,seq,original_card,title,field,topic,source_status,
                    edition,paper_id,locator,source_statement,source_sha256,release_version,release_sha256
                    FROM src.questions;
                CREATE UNIQUE INDEX question_uid ON questions(uid);
                CREATE TABLE papers AS SELECT paper_id,title,authors,journal,year,doi FROM src.papers
                    WHERE paper_id IN (SELECT paper_id FROM questions);
                CREATE TABLE evidence AS SELECT uid,doc_id,role,label,local_link,source_url FROM src.evidence
                    WHERE uid IN (SELECT uid FROM questions);
                CREATE UNIQUE INDEX evidence_ref ON evidence(uid,doc_id);
                CREATE TABLE documents AS SELECT doc_id,local_file,kind,sha256 FROM src.documents
                    WHERE doc_id IN (SELECT doc_id FROM evidence);
            """)
            invalid = index.execute("""SELECT q.uid FROM questions q
                LEFT JOIN papers p USING(paper_id) LEFT JOIN evidence e USING(uid)
                LEFT JOIN documents d USING(doc_id) GROUP BY q.uid
                HAVING p.title IS NULL OR count(d.doc_id) != count(e.doc_id)
                    OR coalesce(sum(e.role='代表原文'),0) != 1""").fetchall()
            counts = [index.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
                      for table in ('papers', 'questions', 'evidence')]
            if invalid or not all(counts):
                raise ValueError('Incomplete paper index')
            with output.open('xb') as stream:
                stream.write(index.serialize())
            return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print('Papers, questions, references:', build(args.archive, args.output))
