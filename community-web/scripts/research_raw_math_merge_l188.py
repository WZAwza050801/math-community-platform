"""Merge complete, disjoint private model receipts without making API calls."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import readonly, snapshot


def merge(inputs: list[Path],output: Path) -> dict:
    if not 2<=len(inputs)<=20 or len({p.resolve(strict=True) for p in inputs})!=len(inputs):
        raise ValueError('Expected 2 to 20 distinct jobs')
    reference=None;all_rows=[];seen=set()
    for path in inputs:
        with closing(readonly(path)) as db:
            schema=db.execute('PRAGMA table_info(tasks)').fetchall()
            manifest=db.execute('SELECT model,renderer_sha256 FROM manifest').fetchall()
            prompt=db.execute('SELECT version FROM prompt_manifest').fetchall()
            signature=(schema,manifest,prompt)
            if reference is None:reference=signature
            elif signature!=reference:raise ValueError('Job schema, model, prompt or renderer differs')
            rows=db.execute('SELECT * FROM tasks ORDER BY uid').fetchall()
            columns=[x[1] for x in schema]
            uid_idx,state_idx=columns.index('uid'),columns.index('state')
            for row in rows:
                if row[uid_idx] in seen or row[state_idx] not in ('ready','no_change','invalid'):
                    raise ValueError('Duplicate or incomplete task')
                seen.add(row[uid_idx])
            all_rows.append(rows)
    snapshot(inputs[0],output)
    with closing(sqlite3.connect(output)) as db,db:
        if len(all_rows)>1:
            placeholders=','.join('?' for _ in reference[0])
            db.executemany('INSERT INTO tasks VALUES('+placeholders+')',[row for batch in all_rows[1:] for row in batch])
        result={'tasks':len(seen),'states':dict(db.execute('SELECT state,count(*) FROM tasks GROUP BY state')),
                'usage':db.execute('SELECT sum(attempts),sum(input_tokens),sum(output_tokens),sum(unknown_usage) FROM tasks').fetchone()}
    return result


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,action='append',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(merge(args.job,args.output)))


if __name__=='__main__':main()
