import pytest
import sqlite3

from site_app.problem_editorial_l186 import validated_evidence, store_evidence


def test_evidence_must_match_representative_paper_and_safe_macro():
    item = {'uid': 'op-1', 'arxiv': '1234.5678', 'source_sha256': 'a' * 64,
            'macros': {'\\Q': '\\mathbb{Q}'}}
    assert validated_evidence([item], {'op-1': '1234.5678'})['op-1'] == item
    with pytest.raises(ValueError):
        validated_evidence([item], {'op-1': '9999.9999'})
    with pytest.raises(ValueError):
        validated_evidence([{**item, 'macros': {'\\Q': '\\href{evil}{Q}'}}], {'op-1': item['arxiv']})
    with pytest.raises(ValueError):
        validated_evidence([item, item], {'op-1': item['arxiv']})


def test_stored_evidence_is_idempotent_and_rejects_conflicts(tmp_path):
    db = tmp_path / 'editorial.sqlite'
    with sqlite3.connect(db):
        pass
    item = {'uid': 'op-1', 'arxiv': '1234.5678', 'source_sha256': 'a' * 64,
            'macros': {'\\Q': '\\mathbb{Q}'}}
    assert store_evidence(db, [item], {'op-1': item['arxiv']}) == 1
    assert store_evidence(db, [item], {'op-1': item['arxiv']}) == 1
    with pytest.raises(ValueError):
        store_evidence(db, [{**item, 'macros': {'\\Q': '\\mathbb{R}'}}], {'op-1': item['arxiv']})
    with sqlite3.connect(db) as conn:
        assert conn.execute('SELECT definition FROM editorial_source_macro').fetchone()[0] == '\\mathbb{Q}'
