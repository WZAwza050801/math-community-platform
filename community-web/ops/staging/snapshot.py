"""Copy a live SQLite database to a new file and verify the copy before publishing it."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile

TABLES = ("users", "topics", "posts", "news", "problems", "notifications",
          "reports", "decisions", "appeals")


def verify(path: Path) -> dict[str, int]:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("SQLite foreign key check failed")
        return {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in TABLES}


def copy_snapshot(source: Path, destination: Path) -> dict[str, int]:
    source = source.resolve(strict=True)
    destination = destination.absolute()
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".snapshot-", dir=destination.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=5)) as current:
            with closing(sqlite3.connect(temporary, timeout=5)) as backup:
                current.backup(backup, pages=256, sleep=0.1)
                backup.execute("PRAGMA journal_mode=DELETE")
        counts = verify(temporary)
        with temporary.open("r+b") as handle:
            os.fsync(handle.fileno())
        # Link publishes atomically and fails if another process created that name.
        os.link(temporary, destination)
        if os.name != "nt":
            directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        return counts
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(copy_snapshot(args.source, args.destination), sort_keys=True))


if __name__ == "__main__":
    main()
