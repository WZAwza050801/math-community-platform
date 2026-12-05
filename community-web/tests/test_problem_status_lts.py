import sqlite3

from site_app import problem_status_lts as ps


def test_ensure_upsert_and_lookup(tmp_path):
    conn = sqlite3.connect(tmp_path / "status.sqlite")
    conn.row_factory = sqlite3.Row
    ps.ensure_schema(conn)
    item = {
        "id": "wp-mahler-s-conjecture",
        "title": "Mahler's conjecture",
        "kind": "known",
        "solved": True,
        "claimed": False,
        "liveAgents": 0,
        "fields": ["Geometry"],
        "difficulty": 60,
        "prize": None,
        "source": "Wikipedia list (not formalized)",
    }
    assert ps.upsert(conn, [("op-2026-010482", item)], checked_at="2026-12-03T00:00:00+00:00") == 1
    rows = ps.lookup(conn, "op-2026-010482")
    assert len(rows) == 1
    row = rows[0]
    assert row["status_kind_label"] == "文献已知（已有 Lean 陈述）"
    assert row["solved"] is True
    assert row["fields"] == ["Geometry"]
    assert ps.lookup(conn, "missing") == []
    conn.close()


def test_load_lts_index_and_crosswalk_rows(tmp_path):
    lts_file = tmp_path / "lts.jsonl"
    lts_file.write_text(
        '{"id":"wp-x","title":"X","kind":"open","solved":false,"claimed":false,'
        '"liveAgents":2,"fields":["Number Theory"],"difficulty":70,"prize":null,"source":"Wikipedia"}\n',
        encoding="utf-8",
    )
    crosswalk = tmp_path / "crosswalk.csv"
    crosswalk.write_text("our_uid,lts_id\nop-2026-000001,wp-x\nop-2026-000002,missing-id\n", encoding="utf-8")
    index = ps.load_lts_index(lts_file)
    rows = ps.rows_from_crosswalk(crosswalk, index)
    assert rows == [("op-2026-000001", index["wp-x"])]
