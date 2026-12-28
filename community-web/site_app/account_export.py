"""Bounded export of explicitly selected records owned by one account."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from itertools import groupby
from pathlib import Path

MAX_RECORDS = 5000
MAX_TEXT_CHARS = 2_000_000
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENT_FILES = 100


class ExportTooLarge(ValueError):
    pass


class ResearchExportUnavailable(ValueError):
    pass


NEWS_DRAFT_FIELDS = ('news_id', 'slug', 'title', 'summary', 'body', 'source_name', 'source_url',
                     'source_published_on', 'edition_on', 'version')


def news_draft_digest(row) -> str:
    content = {name: row[name] for name in NEWS_DRAFT_FIELDS}
    raw = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def checked_news_drafts(rows):
    """Verify new receipts; retain clearly marked legacy records without a digest."""
    for _, group in groupby(rows, key=lambda row: row['news_id']):
        candidate, has_digest, mismatch = None, False, False
        for row in group:
            candidate = {name: row[name] for name in NEWS_DRAFT_FIELDS}
            proof = row['_original_news_sha256']
            if row['_proof_type'] is not None:
                has_digest = True
                if row['_proof_type'] != 'text' or proof != news_draft_digest(candidate):
                    mismatch = True
        if not mismatch:
            candidate['content_integrity'] = 'verified' if has_digest else 'legacy_unverified'
            yield candidate


def build_attachment_export(conn, user, forum_ok: bool) -> tuple[list[dict], list[tuple[str, bytes]]]:
    """Return only currently readable files with an explicit upload ownership binding."""
    from site_app.errors import ApiError
    from site_app.read_api import public_attachment

    if not forum_ok:
        raise ApiError(503, 'forum_unavailable', '附件暂时不能核对，请稍后再试。')
    rows = conn.execute(
        "SELECT a.id,length(a.content) AS size FROM attachments a "
        "JOIN attachment_uploads u ON u.id=a.id AND u.consumed_topic=a.topic_id AND u.consumed_post=a.post_number "
        "JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number "
        "JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id "
        "WHERE u.actor_id=? AND p.author_id=? AND a.state='published' AND p.state='published' "
        "AND t.state='published' AND t.visibility='public' AND c.visibility='public' ORDER BY a.id LIMIT ?",
        (user['forum_user_id'], user['forum_user_id'], MAX_ATTACHMENT_FILES + 1)).fetchall()
    if len(rows) > MAX_ATTACHMENT_FILES or sum(row['size'] for row in rows) > MAX_ATTACHMENT_BYTES:
        raise ExportTooLarge
    metadata, files = [], []
    for row in rows:
        aid = row['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', aid):
            continue  # The existing content endpoint also rejects this identifier.
        attachment = public_attachment(conn, aid, forum_ok=forum_ok, viewer=user)
        if len(attachment['name']) > 255:
            raise ExportTooLarge
        content = bytes(attachment['content'])
        path = 'attachments/' + aid
        metadata.append({'id': aid, 'name': attachment['name'], 'media_type': attachment['media_type'],
                         'size': len(content), 'sha256': hashlib.sha256(content).hexdigest(), 'path': path})
        files.append((path, content))
    return metadata, files


def build_export(conn, user, research_review_path: Path | None = None) -> dict:
    from site_app.publication_notifications import LEGACY_QUOTE_BODY, VISIBLE_NOTIFICATION_SQL

    actor = user['forum_user_id']
    queries = {
        'posts': ("SELECT p.topic_id,p.post_number,p.state,p.version,p.created_at,p.source_markdown,"
                  "CASE WHEN t.author_id=p.author_id THEN t.title ELSE NULL END AS topic_title, "
                  "CASE WHEN p.post_number=1 AND t.author_id=p.author_id THEN rc.kind ELSE NULL END AS research_contribution_kind "
                  "FROM posts p JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id "
                  "LEFT JOIN topic_research_contributions rc ON rc.topic_id=t.id "
                  "WHERE p.author_id=? AND p.state IN ('published','pending','needs_revision') "
                  "AND t.state IN ('published','pending','needs_revision') "
                  "AND t.visibility='public' AND c.visibility='public' "
                  "AND (t.state='published' OR t.author_id=p.author_id) ORDER BY p.id"),
        'original_news_drafts': ("SELECT DISTINCT n.id AS news_id,n.slug,n.title,n.summary,n.body,"
                  "n.source_name,n.source_url,n.source_published_on,n.edition_on,n.version, "
                  "CASE WHEN json_valid(i.response_json) THEN json_extract(i.response_json,'$._original_news_sha256') END AS _original_news_sha256, "
                  "CASE WHEN json_valid(i.response_json) THEN json_type(i.response_json,'$._original_news_sha256') END AS _proof_type "
                  "FROM intents i JOIN news n ON n.id=CASE WHEN json_valid(i.response_json) "
                  "THEN json_extract(i.response_json,'$.newsId') END "
                  "WHERE i.actor_id=? AND i.action='submit-news' AND n.state='draft' AND n.version=1 "
                  "AND CASE WHEN json_valid(i.response_json) THEN "
                  "json_type(i.response_json,'$.duplicate')='false' "
                  "AND json_extract(i.response_json,'$.origin')='member' "
                  "AND json_extract(i.response_json,'$.version')=1 ELSE 0 END ORDER BY n.id"),
        'topic_revision_snapshots': ("SELECT h.id,h.topic_id,h.version,h.created_at,h.source_markdown "
                  "FROM topic_author_revisions h JOIN posts p ON p.id=h.post_id AND p.topic_id=h.topic_id "
                  "AND p.post_number=1 AND p.author_id=h.author_id "
                  "JOIN topics t ON t.id=h.topic_id AND t.author_id=h.author_id "
                  "JOIN communities c ON c.id=t.community_id "
                  "WHERE h.author_id=? AND t.visibility='public' AND c.visibility='public' "
                  "AND ((t.state='published' AND p.state='published') "
                  "OR (t.state IN ('pending','needs_revision') AND p.state='pending')) ORDER BY h.id"),
        'corrections': ("SELECT c.id,p.topic_id,p.post_number,c.state,c.created_at,c.reviewed_at,"
                        "c.expected_version,c.source_markdown,c.reason,c.review_reason "
                        "FROM post_corrections c JOIN posts p ON p.id=c.post_id JOIN topics t ON t.id=p.topic_id "
                        "JOIN communities community ON community.id=t.community_id "
                        "WHERE c.author_id=? AND p.author_id=c.author_id AND p.state != 'withdrawn' "
                        "AND t.state IN ('published','pending','needs_revision') "
                        "AND t.visibility='public' AND community.visibility='public' "
                        "ORDER BY c.id"),
        'reports': ("SELECT id,topic_id,post_number,rule_code,note,state,created_at FROM reports "
                    "WHERE reporter_id=? ORDER BY created_at,id"),
        'appeals': ("SELECT id,decision_id,reason,state,outcome,review_reason,created_at,reviewed_at "
                    "FROM appeals WHERE appellant_id=? ORDER BY created_at,id"),
        'community_follows': ("SELECT f.community_id,f.created_at FROM community_follows f "
                              "JOIN communities c ON c.id=f.community_id WHERE f.user_id=? "
                              "AND c.visibility='public' ORDER BY f.community_id"),
        'user_follows': ("SELECT f.target_id,f.created_at FROM user_follows f JOIN users u ON u.forum_user_id=f.target_id "
                         "WHERE f.user_id=? AND u.closed=0 ORDER BY f.target_id"),
        'bookmark_groups': "SELECT id,name,created_at FROM bookmark_groups WHERE user_id=? ORDER BY id",
        'paper_favorites': ("SELECT f.paper_ref,f.problem_uid,f.created_at,COALESCE(g.group_id,'default') AS group_id "
                            "FROM paper_favorites f LEFT JOIN paper_favorite_groups g USING(user_id,paper_ref) "
                            "WHERE f.user_id=? ORDER BY f.paper_ref"),
        'bookmarks': ("SELECT b.topic_id,b.group_id,b.created_at FROM topic_bookmarks b JOIN topics t ON t.id=b.topic_id "
                      "JOIN communities c ON c.id=t.community_id WHERE b.user_id=? AND t.state='published' "
                      "AND t.visibility='public' AND c.visibility='public' ORDER BY b.topic_id"),
        'likes': ("SELECT l.topic_id,l.post_number FROM likes l JOIN posts p ON p.topic_id=l.topic_id AND p.post_number=l.post_number "
                  "JOIN topics t ON t.id=l.topic_id JOIN communities c ON c.id=t.community_id WHERE l.user_id=? "
                  "AND p.state='published' AND t.state='published' AND t.visibility='public' AND c.visibility='public' "
                  "ORDER BY l.topic_id,l.post_number"),
        'blocks': "SELECT blocked_id FROM blocks WHERE blocker_id=? ORDER BY blocked_id",
        'direct_messages': ("SELECT m.id,m.conversation_id,m.body,m.created_at FROM dm_messages m "
                            "WHERE m.sender_id=? ORDER BY m.id"),
        'direct_message_reports': ("SELECT id,conversation_id,message_id,rule_code,note,state,created_at "
                                   "FROM dm_reports WHERE reporter_id=? ORDER BY created_at,id"),
        'contact_cases': ("SELECT id,category,body,state,reply,created_at,replied_at FROM contact_cases "
                          "WHERE user_id=? ORDER BY created_at,id"),
        'messages_receive_policy': "SELECT receive_policy,updated_at FROM dm_preferences WHERE user_id=?",
        'notifications': ("SELECT n.id,n.body,n.topic_id,n.post_number,n.read_at,n.created_at,n.kind "
                          "FROM notifications n WHERE n.user_id=? AND " + VISIBLE_NOTIFICATION_SQL +
                          " ORDER BY n.created_at,n.id"),
    }
    result = {}
    total_records = total_chars = 0

    def add_rows(name, rows):
        nonlocal total_records, total_chars
        records = []
        for row in rows:
            total_records += 1
            if total_records > MAX_RECORDS:
                raise ExportTooLarge
            record = dict(row)
            total_chars += sum(len(value) for value in record.values() if isinstance(value, str))
            if total_chars > MAX_TEXT_CHARS:
                raise ExportTooLarge
            records.append(record)
        result[name] = records

    for name, query in queries.items():
        params = (actor, LEGACY_QUOTE_BODY) if name == 'notifications' else (actor,)
        rows = conn.execute(query, params)
        add_rows(name, checked_news_drafts(rows) if name == 'original_news_drafts' else rows)

    from site_app.problem_workspace import export_workspace
    workspace = export_workspace(conn, actor)
    assignments = dict(conn.execute('SELECT problem_uid,group_id FROM problem_favorite_groups WHERE user_id=?', (actor,)))
    for favorite in workspace['problem_favorites']:
        favorite['group_id'] = assignments.get(favorite['problem_uid'], 'default')
    for name, rows in workspace.items():
        add_rows(name, rows)

    from site_app.trial_editions import installed as trial_editions_installed
    if trial_editions_installed(conn):
        add_rows('problem_corrections', conn.execute('''SELECT id,uid,seen_version,published_version,
            location,body,source,state,reply,created_at,snapshot FROM campus_corrections
            WHERE user_id=? AND state<>'withdrawn' ORDER BY created_at,id''', (actor,)))

    avatar = conn.execute('SELECT content,version FROM user_avatars WHERE user_id=?', (actor,)).fetchone()
    result['avatar'] = None
    if avatar and avatar['content'] is not None:
        encoded = base64.b64encode(avatar['content']).decode('ascii')
        total_records += 1
        total_chars += len(encoded)
        if total_records > MAX_RECORDS or total_chars > MAX_TEXT_CHARS:
            raise ExportTooLarge
        result['avatar'] = {'media_type': 'image/png', 'version': avatar['version'], 'content_base64': encoded}

    if research_review_path is not None:
        try:
            with closing(sqlite3.connect(research_review_path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as reviews:
                reviews.row_factory = sqlite3.Row
                reviews.execute('PRAGMA query_only=ON')
                reviews.execute('BEGIN')
                for name, query in {
                    'problem_reviews': 'SELECT uid,kind,body,source_hash,draft_revision,created_at FROM research_reviews WHERE actor_id=? ORDER BY id',
                    'card_reviews': 'SELECT card_id,kind,body,source_hash,created_at FROM research_card_reviews WHERE actor_id=? ORDER BY id',
                    'card_draft_reviews': ('SELECT card_id,kind,body,source_hash,draft_revision,draft_hash,created_at '
                                           'FROM research_card_draft_reviews WHERE actor_id=? ORDER BY id'),
                }.items():
                    add_rows(name, reviews.execute(query, (actor,)))
        except (OSError, sqlite3.Error) as exc:
            raise ResearchExportUnavailable from exc
    result['profile'] = {'handle': user['handle'], 'email': user['email'], 'nickname': user['nickname'],
                         'bio': user['bio'], 'research_areas': json.loads(user['research_areas']),
                         'email_verified': bool(user['email_verified']),
                         'campus_eligible': bool(user['campus_eligible']),
                         'campus_badge_visible': bool(user['campus_badge_visible'])}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='identity_profiles'").fetchone():
        add_rows('academic_profile',conn.execute("""SELECT school,department,major,year,level,visible,domain,
                 valid_until,orcid,link FROM identity_profiles WHERE owner=?""",(actor,)))
        add_rows('academic_applications',conn.execute("""SELECT field,evidence,statement,state,decision,updated
                 FROM identity_cases WHERE owner=? ORDER BY id""",(actor,)))
    if total_chars + len(json.dumps(result['profile'], ensure_ascii=False)) > MAX_TEXT_CHARS:
        raise ExportTooLarge
    omitted = ['attachment_bytes', 'browser_drafts', 'note_conflict_drafts', 'post_history', 'removed_content',
               'news_submissions', 'original_avatar_upload', 'account_closure_and_backups', 'external_services',
               'credentials_and_sessions']
    if research_review_path is None:
        omitted.append('research_review_database')
    return {'format': 'community-personal-data-v1', 'scope': result, 'omitted': omitted}
