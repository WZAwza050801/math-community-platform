import sqlite3

import pytest

from test_research_metadata_l188 import make_snapshot
from site_app.internal_archive_builder import build
from site_app.problem_editorial_store import digest, initialize as initialize_editorial
from site_app.research_backup_l188 import backup, verify
from site_app.research_metadata_l188 import project
from site_app.research_review_l188 import add, initialize as initialize_reviews


@pytest.fixture
def inputs(tmp_path):
    source, site, editorial, metadata, reviews = [tmp_path / name for name in
        ('source.sqlite', 'site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite')]
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript('''
          CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict);
          CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);
        ''')
    build(source, site)
    project(source, metadata)
    initialize_editorial(site, editorial)
    initialize_reviews(reviews)
    add(reviews, 'p1', 'teacher', 'a' * 20, 'comment', 'Review', digest('source text'), 0)
    return site, editorial, metadata, reviews


def test_backup_and_restore_verification_preserve_reviews(tmp_path, inputs):
    out = tmp_path / 'backup'
    manifest = backup(*inputs, out)
    assert manifest['counts'] == {'problems': 1, 'cards': 1}
    assert manifest['cross_database_atomic'] is False
    assert verify(out) == manifest
    with sqlite3.connect(out / 'reviews.sqlite') as db:
        assert db.execute('SELECT body FROM research_reviews').fetchone()[0] == 'Review'
        db.execute("UPDATE research_reviews SET body='tampered'")
    with pytest.raises(ValueError, match='checksum mismatch'):
        verify(out)
    with pytest.raises(FileExistsError):
        backup(*inputs, out)


def test_backup_refuses_refresh_collision_and_mismatched_metadata(tmp_path, inputs):
    site, editorial, metadata, reviews = inputs
    lock = site.with_name('.' + site.name + '.l188-refresh.lock')
    lock.write_text('another process')
    with pytest.raises(FileExistsError):
        backup(*inputs, tmp_path / 'locked')
    assert lock.read_text() == 'another process'
    lock.unlink()
    with sqlite3.connect(metadata) as db:
        db.execute("UPDATE source_statement_hash SET sha256=?", ('f' * 64,))
    output = tmp_path / 'mismatch'
    with pytest.raises(ValueError, match='identities do not match'):
        backup(site, editorial, metadata, reviews, output)
    assert not (output / 'manifest.json').exists()
    assert not lock.exists()


def test_backup_refuses_wrong_review_database(tmp_path, inputs):
    site, editorial, metadata, _ = inputs
    empty = tmp_path / 'wrong.sqlite'
    with sqlite3.connect(empty) as db:
        db.execute('CREATE TABLE unrelated(id)')
    with pytest.raises(ValueError, match='missing required tables: reviews'):
        backup(site, editorial, metadata, empty, tmp_path / 'wrong-backup')
    assert not (tmp_path / 'wrong-backup' / 'manifest.json').exists()


def test_backup_and_restore_include_separate_card_reviews(tmp_path, inputs):
    from site_app.research_card_review_l188 import add_card, initialize_cards, list_for_card
    reviews = inputs[3]
    initialize_cards(reviews)
    add_card(reviews, 'card-1', 'teacher', 'c' * 20, 'comment', 'Card review', digest('card source'))
    add_card(reviews, 'card-1', 'teacher', 'd' * 20, 'needs_revision', 'Draft review', digest('card source'), 1, digest('draft'))
    out = tmp_path / 'backup-with-cards'
    backup(*inputs, out)
    verify(out)
    restored = tmp_path / 'restored-reviews.sqlite'
    with sqlite3.connect((out/'reviews.sqlite').resolve().as_uri()+'?mode=ro',uri=True) as src, sqlite3.connect(restored) as dst:
        src.backup(dst)
    notes = list_for_card(restored, 'card-1')
    assert {(note['body'],note['draft_revision']) for note in notes} == {('Card review',0),('Draft review',1)}
    with sqlite3.connect(restored) as db:
        assert db.execute('SELECT body FROM research_reviews').fetchone()[0] == 'Review'


def test_backup_includes_card_draft_history(tmp_path, inputs):
    from site_app.research_card_editorial_l188 import initialize, read_card_draft
    editorial = inputs[1]
    initialize(editorial)
    with sqlite3.connect(editorial) as db:
        db.execute('''INSERT INTO card_editorial_history
            (card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
            VALUES(?,?,?,?,?,?,?,?)''', ('card-1',1,digest('old source'),'old source','Title',
                                         '<!-- problem-markdown-v1 -->\n## Title\n\nDraft','manual','source'))
    out = tmp_path / 'backup-with-card-draft'
    backup(*inputs, out)
    verify(out)
    with sqlite3.connect((out/'editorial.sqlite').resolve().as_uri()+'?mode=ro',uri=True) as src, \
            sqlite3.connect(tmp_path/'restored-editorial.sqlite') as dst:
        src.backup(dst)
    restored = read_card_draft(tmp_path/'restored-editorial.sqlite', 'card-1', 'old source')
    assert restored['source_text'] == 'old source' and restored['origin'] == 'manual' and not restored['stale']
