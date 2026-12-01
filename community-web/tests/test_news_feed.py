from contextlib import closing
from datetime import date

from site_app.db import connect, init_db
from site_app.news_feed import Paper, fill_editions


def test_empty_source_day_uses_distinct_recent_papers_and_keeps_actual_source_date(tmp_path):
    first = date(2026, 11, 27)
    second = date(2026, 11, 28)

    class Feed:
        def papers(self, day):
            if day != first:
                return []
            return [
                Paper("2611.00001", "Algebra paper", ("A. Author",), "AC", first),
                Paper("2611.00002", "Geometry paper", ("B. Author",), "AG", first),
                Paper("2611.00003", "Topology paper", ("C. Author",), "AT", first),
            ]

    database = tmp_path / "news.sqlite"
    init_db(database)
    assert fill_editions(database, Feed(), first, second, 1) == {"added": 2, "daysBelowTarget": 0}
    assert fill_editions(database, Feed(), first, second, 1) == {"added": 0, "daysBelowTarget": 0}

    with closing(connect(database)) as conn, conn:
        rows = conn.execute(
            "SELECT id, source_published_on, edition_on FROM news ORDER BY edition_on"
        ).fetchall()
        assert [tuple(row) for row in rows] == [
            ("arxiv-2611.00001", first.isoformat(), first.isoformat()),
            ("arxiv-2611.00002", first.isoformat(), second.isoformat()),
        ]
        conn.execute("UPDATE news SET state = 'withdrawn' WHERE id = ?", (rows[1]["id"],))

    assert fill_editions(database, Feed(), second, second, 1) == {"added": 1, "daysBelowTarget": 0}
    with closing(connect(database)) as conn:
        assert conn.execute("SELECT state FROM news WHERE id = ?", (rows[1]["id"],)).fetchone()[0] == "withdrawn"
