"""站点 SQLite：迁移、连接和演示数据装载。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from site_app.demo_data import DEMO_ATTACHMENTS, build_demo
from site_app.reply_visibility import visible_post_source
from site_app.textutil import normalize_query

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  forum_user_id TEXT PRIMARY KEY,
  handle TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  nickname TEXT NOT NULL,
  bio TEXT NOT NULL DEFAULT '',
  research_areas TEXT NOT NULL DEFAULT '[]',
  campus_eligible INTEGER NOT NULL DEFAULT 0,
  campus_badge_visible INTEGER NOT NULL DEFAULT 0,
  email_verified INTEGER NOT NULL DEFAULT 0,
  roles TEXT NOT NULL DEFAULT '[]',
  trust_base INTEGER NOT NULL DEFAULT 10,
  private_note TEXT,
  closed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  forum_user_id TEXT NOT NULL,
  generation INTEGER NOT NULL,
  csrf TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_closures (
  id TEXT PRIMARY KEY,
  forum_user_id TEXT NOT NULL UNIQUE,
  intent_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_tokens (
  token TEXT PRIMARY KEY,
  forum_user_id TEXT NOT NULL,
  purpose TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  consumed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS campus_auth_events (
  id INTEGER PRIMARY KEY,
  actor_id TEXT NOT NULL,
  action TEXT NOT NULL,
  occurred_at TEXT NOT NULL,
  FOREIGN KEY (actor_id) REFERENCES users(forum_user_id)
);

CREATE TABLE IF NOT EXISTS campus_login_windows (
  scope TEXT NOT NULL,
  window INTEGER NOT NULL,
  attempts INTEGER NOT NULL,
  PRIMARY KEY (scope, window)
);
CREATE INDEX IF NOT EXISTS campus_login_windows_age ON campus_login_windows(window);

CREATE TABLE IF NOT EXISTS communities (
  id TEXT PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  group_name TEXT NOT NULL,
  name TEXT NOT NULL,
  description TEXT NOT NULL,
  forum_category_id INTEGER NOT NULL,
  visibility TEXT NOT NULL,
  topic_premod INTEGER NOT NULL,
  reply_premod INTEGER NOT NULL,
  pinned_topic_ids TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS topics (
  id INTEGER PRIMARY KEY,
  community_id TEXT NOT NULL,
  title TEXT NOT NULL,
  author_id TEXT NOT NULL,
  state TEXT NOT NULL,
  visibility TEXT NOT NULL,
  published_at TEXT,
  last_public_activity_at TEXT,
  views INTEGER,
  views_known INTEGER NOT NULL,
  reply_count INTEGER,
  like_count INTEGER,
  version INTEGER NOT NULL,
  intent_id TEXT,
  private_note TEXT,
  review_reason TEXT,
  topic_kind TEXT,
  highlight TEXT
);

CREATE TABLE IF NOT EXISTS topic_research_contributions (
  topic_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('subquestion', 'partial_result', 'counterexample', 'literature', 'attempt'))
);

CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY,
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  author_id TEXT NOT NULL,
  source_markdown TEXT NOT NULL,
  state TEXT NOT NULL,
  created_at TEXT NOT NULL,
  quote_topic_id INTEGER,
  quote_post_number INTEGER,
  quote_excerpt TEXT,
  quote_source_version INTEGER,
  version INTEGER NOT NULL,
  intent_id TEXT,
  anonymous INTEGER NOT NULL DEFAULT 0,
  UNIQUE (topic_id, post_number)
);
CREATE INDEX IF NOT EXISTS posts_public_author_id ON posts(author_id, id DESC) WHERE state='published';

CREATE TABLE IF NOT EXISTS attachments (
  id TEXT PRIMARY KEY,
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  name TEXT NOT NULL,
  media_type TEXT NOT NULL CHECK (media_type IN ('image/png', 'image/jpeg', 'image/webp', 'image/gif', 'application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'text/plain', 'application/zip')),
  content BLOB NOT NULL CHECK (length(content) <= 20971520),
  state TEXT NOT NULL CHECK (state IN ('published', 'withdrawn')),
  FOREIGN KEY (topic_id, post_number) REFERENCES posts(topic_id, post_number)
);

CREATE TABLE IF NOT EXISTS attachment_uploads (
  id TEXT PRIMARY KEY,
  actor_id TEXT NOT NULL,
  intent_id TEXT NOT NULL,
  body_hash TEXT NOT NULL,
  content BLOB CHECK (content IS NULL OR length(content) <= 20971520),
  name TEXT,
  media_type TEXT NOT NULL DEFAULT 'image/png',
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  consumed_topic INTEGER,
  consumed_post INTEGER,
  UNIQUE (actor_id, intent_id)
);

CREATE TABLE IF NOT EXISTS news (
  id TEXT PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  summary TEXT NOT NULL,
  body TEXT NOT NULL,
  source_name TEXT,
  source_url TEXT,
  source_published_on TEXT,
  edition_on TEXT,
  byline TEXT NOT NULL,
  published_at TEXT,
  updated_at TEXT,
  state TEXT NOT NULL,
  image_url TEXT,
  problem_uids TEXT NOT NULL,
  topic_id INTEGER,
  post_number INTEGER,
  version INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS news_leads (
  fingerprint TEXT PRIMARY KEY,
  news_id TEXT NOT NULL,
  origin TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS problems (
  problem_uid TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  statement TEXT NOT NULL,
  assumptions TEXT,
  overall_status TEXT NOT NULL,
  scope_kind TEXT NOT NULL,
  parent_uid TEXT,
  classifications TEXT NOT NULL
);

-- 题库批次会重建 problems；个人工作区保留逻辑 UID，并在读取时重核发布权限。
CREATE TABLE IF NOT EXISTS problem_favorites (
  user_id TEXT NOT NULL,
  problem_uid TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, problem_uid)
);

CREATE TABLE IF NOT EXISTS problem_notes (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  problem_uid TEXT NOT NULL,
  source_version INTEGER NOT NULL CHECK (source_version > 0),
  body TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK (revision > 0),
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS problem_notes_owner_uid
  ON problem_notes (user_id, problem_uid, id);

CREATE TABLE IF NOT EXISTS problem_aliases (
  alias TEXT PRIMARY KEY,
  problem_uid TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY,
  problem_uid TEXT,
  title TEXT NOT NULL,
  locator TEXT NOT NULL,
  href TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  problem_uid TEXT NOT NULL,
  event_type TEXT NOT NULL,
  occurred_on TEXT NOT NULL,
  date_precision TEXT NOT NULL,
  scope TEXT NOT NULL,
  statement_ref TEXT NOT NULL,
  source_title TEXT NOT NULL,
  source_href TEXT,
  verification_status TEXT NOT NULL,
  supersedes_id TEXT,
  contributor_handle TEXT,
  affects_overall INTEGER NOT NULL,
  is_public INTEGER NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  basis_event_ids TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS archive_editor_events (
  id TEXT PRIMARY KEY,
  problem_uid TEXT NOT NULL,
  event_type TEXT NOT NULL,
  occurred_on TEXT NOT NULL,
  date_precision TEXT NOT NULL,
  scope TEXT NOT NULL,
  statement_ref TEXT NOT NULL,
  source_title TEXT NOT NULL,
  source_href TEXT,
  verification_status TEXT NOT NULL,
  supersedes_id TEXT,
  contributor_handle TEXT,
  affects_overall INTEGER NOT NULL,
  is_public INTEGER NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  basis_event_ids TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS archive_event_floor_sources (
  event_id TEXT PRIMARY KEY,
  source_href TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  post_version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS archive_withdrawn (
  problem_uid TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS archive_hidden_events (
  event_id TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS archive_imported_retractions (
  event_id TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS archive_source_identity (
  id TEXT PRIMARY KEY,
  problem_uid TEXT NOT NULL,
  href TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topic_problems (
  problem_uid TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  post_number INTEGER,
  PRIMARY KEY (problem_uid, topic_id)
);

CREATE TABLE IF NOT EXISTS archive_editor_topic_links (
  problem_uid TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  actor_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (problem_uid, topic_id)
);

CREATE TABLE IF NOT EXISTS archive_topic_link_state (
  problem_uid TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('visible', 'withdrawn')),
  version INTEGER NOT NULL CHECK (version >= 2),
  PRIMARY KEY (problem_uid, topic_id)
);

CREATE TABLE IF NOT EXISTS archive_topic_link_changes (
  id INTEGER PRIMARY KEY,
  problem_uid TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  action TEXT NOT NULL,
  old_post_number INTEGER,
  new_post_number INTEGER,
  actor_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  version INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cards (
  card_uid TEXT PRIMARY KEY,
  problem_uid TEXT,
  isolation_reason TEXT
);

CREATE TABLE IF NOT EXISTS search_doc (
  doc_key TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  title TEXT NOT NULL,
  normalized_title TEXT NOT NULL,
  body TEXT NOT NULL,
  published_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS list_snapshot (
  id TEXT PRIMARY KEY,
  signature TEXT NOT NULL,
  ids_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS intents (
  actor_id TEXT NOT NULL,
  action TEXT NOT NULL,
  intent_id TEXT NOT NULL,
  body_hash TEXT NOT NULL,
  response_json TEXT NOT NULL,
  PRIMARY KEY (actor_id, action, intent_id)
);

CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  reporter_id TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  rule_code TEXT NOT NULL,
  note TEXT NOT NULL,
  state TEXT NOT NULL,
  version INTEGER NOT NULL,
  intent_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
  id TEXT PRIMARY KEY,
  report_id TEXT,
  subject_user_id TEXT NOT NULL,
  actor_id TEXT NOT NULL,
  rule_code TEXT NOT NULL,
  reason TEXT NOT NULL,
  points_delta INTEGER NOT NULL,
  action TEXT NOT NULL,
  version INTEGER NOT NULL,
  appeal_state TEXT NOT NULL,
  restriction_kind TEXT,
  restriction_enabled INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT,
  created_at TEXT NOT NULL,
  intent_id TEXT
);

CREATE TABLE IF NOT EXISTS ledger (
  id TEXT PRIMARY KEY,
  decision_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  delta INTEGER NOT NULL,
  kind TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ledger_one_reversal
  ON ledger(decision_id) WHERE kind = 'reversal';

CREATE TABLE IF NOT EXISTS appeals (
  id TEXT PRIMARY KEY,
  decision_id TEXT NOT NULL UNIQUE,
  appellant_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  state TEXT NOT NULL,
  version INTEGER NOT NULL,
  reviewer_id TEXT,
  outcome TEXT,
  review_reason TEXT,
  reviewed_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS blocks (
  blocker_id TEXT NOT NULL,
  blocked_id TEXT NOT NULL,
  PRIMARY KEY (blocker_id, blocked_id)
);

CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  body TEXT NOT NULL,
  topic_id INTEGER,
  post_number INTEGER,
  read_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS post_versions (
  id INTEGER PRIMARY KEY,
  post_id INTEGER NOT NULL,
  source_markdown TEXT NOT NULL,
  version INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topic_author_revisions (
  id INTEGER PRIMARY KEY,
  post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
  author_id TEXT NOT NULL,
  source_markdown TEXT NOT NULL,
  version INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS topic_author_revisions_owner ON topic_author_revisions(topic_id, post_id, author_id, id);

CREATE TABLE IF NOT EXISTS post_corrections (
  id INTEGER PRIMARY KEY,
  post_id INTEGER NOT NULL,
  author_id TEXT NOT NULL,
  source_markdown TEXT NOT NULL,
  reason TEXT NOT NULL,
  expected_version INTEGER NOT NULL,
  state TEXT NOT NULL,
  created_at TEXT NOT NULL,
  reviewed_at TEXT,
  reviewer_id TEXT,
  review_reason TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS post_corrections_pending ON post_corrections(post_id) WHERE state = 'pending';
CREATE INDEX IF NOT EXISTS post_corrections_post_state ON post_corrections(post_id, state);

CREATE TABLE IF NOT EXISTS likes (
  user_id TEXT NOT NULL,
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  PRIMARY KEY (user_id, topic_id, post_number)
);

CREATE TABLE IF NOT EXISTS post_negative_feedback (
  user_id TEXT NOT NULL REFERENCES users(forum_user_id),
  topic_id INTEGER NOT NULL,
  post_number INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, topic_id, post_number),
  FOREIGN KEY (topic_id, post_number) REFERENCES posts(topic_id, post_number)
);
CREATE INDEX IF NOT EXISTS post_negative_feedback_floor ON post_negative_feedback(topic_id, post_number);

CREATE TABLE IF NOT EXISTS archive_batch (
  batch_id TEXT PRIMARY KEY,
  manifest_hash TEXT NOT NULL,
  state TEXT NOT NULL,
  counts_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS archive_active (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  batch_id TEXT
);

CREATE TABLE IF NOT EXISTS archive_snapshot (
  batch_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  item_key TEXT NOT NULL,
  body_json TEXT NOT NULL,
  withdrawn INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (batch_id, kind, item_key)
);
"""

FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
  doc_key UNINDEXED,
  title,
  body,
  tokenize = 'trigram'
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_db(path: Path) -> None:
    from site_app.followers import FOLLOWERS_SCHEMA
    from site_app.social_schema import SOCIAL_SCHEMA
    from site_app.taxonomy import TAXONOMY_SCHEMA
    from site_app.contact import CONTACT_SCHEMA

    with connect(path) as conn:
        conn.executescript(SCHEMA)
        conn.executescript(FTS)
        conn.executescript(SOCIAL_SCHEMA)
        conn.executescript(FOLLOWERS_SCHEMA)
        conn.executescript(TAXONOMY_SCHEMA)
        conn.executescript(CONTACT_SCHEMA)
        from site_app.campus_friends import SCHEMA as friend_schema
        from site_app.campus_live import SCHEMA as live_schema
        from site_app.campus_spaces import SCHEMA as room_schema
        from site_app.campus_sharing import SCHEMA as sharing_schema
        from site_app.space_realtime import SCHEMA as realtime_schema
        from site_app.space_files import SCHEMA as files_schema
        from site_app.space_schedule import SCHEMA as schedule_schema
        from site_app.space_minutes import SCHEMA as minutes_schema
        conn.executescript(friend_schema + live_schema + room_schema + sharing_schema + realtime_schema
                           + files_schema + schedule_schema + minutes_schema)
        _upgrade_attachment_tables(conn)
        if not conn.in_transaction:
            conn.execute('BEGIN IMMEDIATE')
        from site_app.avatar import ensure_schema as ensure_avatar_schema
        ensure_avatar_schema(conn)
        from site_app.problem_status_lts import ensure_schema as ensure_problem_status_schema
        ensure_problem_status_schema(conn)
        notification_columns = {row['name'] for row in conn.execute('PRAGMA table_info(notifications)')}
        if 'kind' not in notification_columns:
            conn.execute("ALTER TABLE notifications ADD COLUMN kind TEXT NOT NULL DEFAULT 'legacy'")
        if 'event_key' not in notification_columns:
            conn.execute('ALTER TABLE notifications ADD COLUMN event_key TEXT')
        notification_info = {row['name']: row for row in conn.execute('PRAGMA table_info(notifications)')}
        kind, event_key = notification_info['kind'], notification_info['event_key']
        kind_default = str(kind['dflt_value'] or '').strip().strip('()').strip().strip("'\"")
        event_default = event_key['dflt_value']
        if (kind['type'].upper() != 'TEXT' or not kind['notnull'] or kind['pk'] or kind_default != 'legacy'
                or event_key['type'].upper() != 'TEXT' or event_key['notnull'] or event_key['pk']
                or (event_default is not None and str(event_default).strip().upper() != 'NULL')):
            raise RuntimeError('通知事件字段与预期不一致，迁移已回滚。')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS notifications_user_event '
                     'ON notifications(user_id,event_key) WHERE event_key IS NOT NULL')
        index = conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='notifications_user_event'").fetchone()
        normalized_index = ''.join((index['sql'] if index and index['sql'] else '').lower().split()).replace('"', '').replace('`', '')
        if normalized_index != ('createuniqueindexnotifications_user_eventonnotifications'
                                '(user_id,event_key)whereevent_keyisnotnull'):
            raise RuntimeError('通知事件索引与预期不一致，迁移已回滚。')
        conn.execute('CREATE INDEX IF NOT EXISTS notifications_user_unread '
                     'ON notifications(user_id,read_at,created_at,id)')
        topic_columns = {row["name"] for row in conn.execute("PRAGMA table_info(topics)")}
        if "topic_kind" not in topic_columns:
            conn.execute("ALTER TABLE topics ADD COLUMN topic_kind TEXT")
        if 'reply_locked_at' not in topic_columns:
            conn.execute('ALTER TABLE topics ADD COLUMN reply_locked_at TEXT')
        lock_column = next(row for row in conn.execute('PRAGMA table_info(topics)') if row['name'] == 'reply_locked_at')
        if (lock_column['type'].upper() != 'TEXT' or lock_column['notnull'] or lock_column['pk']
                or (lock_column['dflt_value'] is not None and str(lock_column['dflt_value']).strip().upper() != 'NULL')):
            raise RuntimeError('主题锁定字段与预期不一致，迁移已回滚。')
        if 'exclude_from_hot' not in topic_columns:
            conn.execute('ALTER TABLE topics ADD COLUMN exclude_from_hot INTEGER NOT NULL DEFAULT 0')
        hot_column = next(row for row in conn.execute('PRAGMA table_info(topics)') if row['name'] == 'exclude_from_hot')
        if (hot_column['type'].upper() != 'INTEGER' or not hot_column['notnull'] or hot_column['pk']
                or str(hot_column['dflt_value'] or '').strip().strip('()') != '0'):
            raise RuntimeError('热门排除字段与预期不一致，迁移已回滚。')
        if 'highlight' not in topic_columns:
            conn.execute('ALTER TABLE topics ADD COLUMN highlight TEXT')
        highlight_column = next(row for row in conn.execute('PRAGMA table_info(topics)') if row['name'] == 'highlight')
        if (highlight_column['type'].upper() != 'TEXT' or highlight_column['notnull'] or highlight_column['pk']
                or (highlight_column['dflt_value'] is not None and str(highlight_column['dflt_value']).strip().upper() != 'NULL')):
            raise RuntimeError('主题高亮字段与预期不一致，迁移已回滚。')
        conn.execute('''CREATE TABLE IF NOT EXISTS topic_moderation_actions (
            id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL, actor_id TEXT NOT NULL,
            action TEXT NOT NULL, reason TEXT NOT NULL, version_before INTEGER NOT NULL,
            version_after INTEGER NOT NULL, intent_id TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(actor_id, intent_id))''')
        action_columns = {row['name']: row for row in conn.execute('PRAGMA table_info(topic_moderation_actions)')}
        required_action_columns = {'topic_id': 'INTEGER', 'actor_id': 'TEXT', 'action': 'TEXT', 'reason': 'TEXT',
                                   'version_before': 'INTEGER', 'version_after': 'INTEGER',
                                   'intent_id': 'TEXT', 'created_at': 'TEXT'}
        action_indexes = [tuple(item['name'] for item in conn.execute('SELECT name FROM pragma_index_info(?)', (row['name'],)))
                          for row in conn.execute('PRAGMA index_list(topic_moderation_actions)')
                          if row['unique'] and not row['partial']]
        if (not action_columns.get('id') or action_columns['id']['type'].upper() != 'INTEGER' or not action_columns['id']['pk']
                or any(name not in action_columns or action_columns[name]['type'].upper() != kind or not action_columns[name]['notnull']
                       for name, kind in required_action_columns.items())
                or ('actor_id', 'intent_id') not in action_indexes):
            raise RuntimeError('主题操作记录表与预期不一致，迁移已回滚。')
        if 'subject_user_id' not in action_columns:
            conn.execute('ALTER TABLE topic_moderation_actions ADD COLUMN subject_user_id TEXT')
        subject_column = next(row for row in conn.execute('PRAGMA table_info(topic_moderation_actions)') if row['name'] == 'subject_user_id')
        if subject_column['type'].upper() != 'TEXT' or subject_column['notnull'] or subject_column['pk'] or subject_column['dflt_value'] is not None:
            raise RuntimeError('主题操作对象字段与预期不一致，迁移已回滚。')
        if 'content_snapshot' not in action_columns:
            conn.execute('ALTER TABLE topic_moderation_actions ADD COLUMN content_snapshot TEXT')
        topic_snapshot = next(row for row in conn.execute('PRAGMA table_info(topic_moderation_actions)') if row['name'] == 'content_snapshot')
        if topic_snapshot['type'].upper() != 'TEXT' or topic_snapshot['notnull'] or topic_snapshot['pk'] or topic_snapshot['dflt_value'] is not None:
            raise RuntimeError('主题操作快照字段与预期不一致，迁移已回滚。')
        conn.execute('''CREATE TABLE IF NOT EXISTS floor_moderation_actions (
            id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL, post_number INTEGER NOT NULL,
            actor_id TEXT NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL,
            topic_version_before INTEGER NOT NULL, topic_version_after INTEGER NOT NULL,
            post_version_before INTEGER NOT NULL, post_version_after INTEGER NOT NULL,
            intent_id TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(actor_id,intent_id))''')
        floor_columns = {row['name']: row for row in conn.execute('PRAGMA table_info(floor_moderation_actions)')}
        floor_required = {'topic_id': 'INTEGER', 'post_number': 'INTEGER', 'actor_id': 'TEXT', 'action': 'TEXT',
                          'reason': 'TEXT', 'topic_version_before': 'INTEGER', 'topic_version_after': 'INTEGER',
                          'post_version_before': 'INTEGER', 'post_version_after': 'INTEGER',
                          'intent_id': 'TEXT', 'created_at': 'TEXT'}
        floor_indexes = [tuple(item['name'] for item in conn.execute('SELECT name FROM pragma_index_info(?)', (row['name'],)))
                         for row in conn.execute('PRAGMA index_list(floor_moderation_actions)')
                         if row['unique'] and not row['partial']]
        if (not floor_columns.get('id') or floor_columns['id']['type'].upper() != 'INTEGER' or not floor_columns['id']['pk']
                or any(name not in floor_columns or floor_columns[name]['type'].upper() != kind or not floor_columns[name]['notnull']
                       for name, kind in floor_required.items()) or ('actor_id', 'intent_id') not in floor_indexes):
            raise RuntimeError('楼层操作记录表与预期不一致，迁移已回滚。')
        if 'subject_user_id' not in floor_columns:
            conn.execute('ALTER TABLE floor_moderation_actions ADD COLUMN subject_user_id TEXT')
        floor_subject = next(row for row in conn.execute('PRAGMA table_info(floor_moderation_actions)') if row['name'] == 'subject_user_id')
        if floor_subject['type'].upper() != 'TEXT' or floor_subject['notnull'] or floor_subject['pk'] or floor_subject['dflt_value'] is not None:
            raise RuntimeError('楼层操作对象字段与预期不一致，迁移已回滚。')
        if 'content_snapshot' not in floor_columns:
            conn.execute('ALTER TABLE floor_moderation_actions ADD COLUMN content_snapshot TEXT')
        floor_snapshot = next(row for row in conn.execute('PRAGMA table_info(floor_moderation_actions)') if row['name'] == 'content_snapshot')
        if floor_snapshot['type'].upper() != 'TEXT' or floor_snapshot['notnull'] or floor_snapshot['pk'] or floor_snapshot['dflt_value'] is not None:
            raise RuntimeError('楼层操作快照字段与预期不一致，迁移已回滚。')
        conn.execute('CREATE INDEX IF NOT EXISTS floor_moderation_lookup ON floor_moderation_actions(topic_id,post_number,id)')
        floor_lookup = next((row for row in conn.execute('PRAGMA index_list(floor_moderation_actions)') if row['name'] == 'floor_moderation_lookup'), None)
        floor_lookup_columns = tuple(row['name'] for row in conn.execute('SELECT name FROM pragma_index_info(?)', ('floor_moderation_lookup',)))
        if floor_lookup is None or floor_lookup['unique'] or floor_lookup['partial'] or floor_lookup_columns != ('topic_id', 'post_number', 'id'):
            raise RuntimeError('楼层操作记录索引与预期不一致，迁移已回滚。')
        conn.execute('''CREATE TABLE IF NOT EXISTS reply_review_actions (
            id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL, post_number INTEGER NOT NULL,
            post_id INTEGER NOT NULL UNIQUE, actor_id TEXT NOT NULL, subject_user_id TEXT NOT NULL,
            reason TEXT NOT NULL, post_version_before INTEGER NOT NULL, post_version_after INTEGER NOT NULL,
            intent_id TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(actor_id,intent_id))''')
        review_columns = {row['name']: row for row in conn.execute('PRAGMA table_info(reply_review_actions)')}
        review_required = {'topic_id': 'INTEGER', 'post_number': 'INTEGER', 'post_id': 'INTEGER', 'actor_id': 'TEXT',
                           'subject_user_id': 'TEXT', 'reason': 'TEXT', 'post_version_before': 'INTEGER',
                           'post_version_after': 'INTEGER', 'intent_id': 'TEXT', 'created_at': 'TEXT'}
        review_indexes = [tuple(item['name'] for item in conn.execute('SELECT name FROM pragma_index_info(?)', (row['name'],)))
                          for row in conn.execute('PRAGMA index_list(reply_review_actions)') if row['unique'] and not row['partial']]
        if (not review_columns.get('id') or review_columns['id']['type'].upper() != 'INTEGER' or not review_columns['id']['pk']
                or any(name not in review_columns or review_columns[name]['type'].upper() != kind or not review_columns[name]['notnull']
                       for name, kind in review_required.items()) or ('post_id',) not in review_indexes
                or ('actor_id', 'intent_id') not in review_indexes):
            raise RuntimeError('回复审核记录表与预期不一致，迁移已回滚。')
        if 'action' not in review_columns:
            conn.execute('ALTER TABLE reply_review_actions ADD COLUMN action TEXT')
        action_column = next(row for row in conn.execute('PRAGMA table_info(reply_review_actions)') if row['name'] == 'action')
        if (action_column['type'].upper() != 'TEXT' or action_column['notnull'] or action_column['pk']
                or action_column['dflt_value'] is not None):
            raise RuntimeError('回复审核记录表与预期不一致，迁移已回滚。')
        conn.execute('''CREATE TABLE IF NOT EXISTS site_notices (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL,
            starts_at TEXT, ends_at TEXT, published_at TEXT, updated_by TEXT NOT NULL, version INTEGER NOT NULL)''')
        notice_columns = {row['name']: row for row in conn.execute('PRAGMA table_info(site_notices)')}
        notice_required = {'title': 'TEXT', 'body': 'TEXT', 'state': 'TEXT', 'starts_at': 'TEXT',
                           'ends_at': 'TEXT', 'published_at': 'TEXT', 'updated_by': 'TEXT', 'version': 'INTEGER'}
        if (not notice_columns.get('id') or notice_columns['id']['type'].upper() != 'INTEGER' or not notice_columns['id']['pk']
                or any(name not in notice_columns or notice_columns[name]['type'].upper() != kind
                       for name, kind in notice_required.items())
                or any(not notice_columns[name]['notnull'] for name in ('title', 'body', 'state', 'updated_by', 'version'))
                or any(notice_columns[name]['notnull'] for name in ('starts_at', 'ends_at', 'published_at'))):
            raise RuntimeError('公告表与预期不一致，迁移已回滚。')
        conn.execute('''CREATE TABLE IF NOT EXISTS topic_features (
            topic_id INTEGER PRIMARY KEY, reason TEXT NOT NULL, source TEXT NOT NULL, rank INTEGER NOT NULL,
            state TEXT NOT NULL, starts_at TEXT, ends_at TEXT, updated_by TEXT NOT NULL, version INTEGER NOT NULL)''')
        feature_columns = {row['name']: row for row in conn.execute('PRAGMA table_info(topic_features)')}
        feature_required = {'reason': 'TEXT', 'source': 'TEXT', 'rank': 'INTEGER', 'state': 'TEXT',
                            'starts_at': 'TEXT', 'ends_at': 'TEXT', 'updated_by': 'TEXT', 'version': 'INTEGER'}
        if (not feature_columns.get('topic_id') or feature_columns['topic_id']['type'].upper() != 'INTEGER'
                or not feature_columns['topic_id']['pk']
                or any(name not in feature_columns or feature_columns[name]['type'].upper() != kind
                       for name, kind in feature_required.items())
                or any(not feature_columns[name]['notnull'] for name in ('reason', 'source', 'rank', 'state', 'updated_by', 'version'))
                or any(feature_columns[name]['notnull'] for name in ('starts_at', 'ends_at'))):
            raise RuntimeError('主题精选表与预期不一致，迁移已回滚。')
        conn.execute('CREATE INDEX IF NOT EXISTS likes_topic_post ON likes(topic_id,post_number)')
        like_index = next((row for row in conn.execute('PRAGMA index_list(likes)') if row['name'] == 'likes_topic_post'), None)
        like_index_columns = tuple(row['name'] for row in conn.execute('SELECT name FROM pragma_index_info(?)', ('likes_topic_post',)))
        if like_index is None or like_index['unique'] or like_index['partial'] or like_index_columns != ('topic_id', 'post_number'):
            raise RuntimeError('楼层赞同索引与预期不一致，迁移已回滚。')
        post_columns = {row["name"] for row in conn.execute("PRAGMA table_info(posts)")}
        if "quote_source_version" not in post_columns:
            conn.execute("ALTER TABLE posts ADD COLUMN quote_source_version INTEGER")
        # W8-04：匿名只是读者投影开关，真实作者始终留在 author_id；缺列视为公开。
        if "anonymous" not in post_columns:
            conn.execute("ALTER TABLE posts ADD COLUMN anonymous INTEGER NOT NULL DEFAULT 0")
        anonymous_column = next(row for row in conn.execute("PRAGMA table_info(posts)") if row['name'] == 'anonymous')
        if (anonymous_column['type'].upper() != 'INTEGER' or not anonymous_column['notnull'] or anonymous_column['pk']
                or str(anonymous_column['dflt_value'] or '').strip().strip('()') != '0'):
            raise RuntimeError('楼层匿名字段与预期不一致，迁移已回滚。')
        news_columns = {row["name"] for row in conn.execute("PRAGMA table_info(news)")}
        if "source_published_on" not in news_columns:
            conn.execute("ALTER TABLE news ADD COLUMN source_published_on TEXT")
        if "edition_on" not in news_columns:
            conn.execute("ALTER TABLE news ADD COLUMN edition_on TEXT")
        if "updated_at" not in news_columns:
            conn.execute("ALTER TABLE news ADD COLUMN updated_at TEXT")
        for table in ("events", "archive_editor_events"):
            event_columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            if "basis_event_ids" not in event_columns:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN basis_event_ids TEXT NOT NULL DEFAULT '[]'")
        _recover_editor_events(conn)
        conn.execute("INSERT OR IGNORE INTO archive_withdrawn (problem_uid) SELECT item_key FROM archive_snapshot WHERE kind = 'withdrawn' AND withdrawn = 1")
        conn.execute("INSERT OR IGNORE INTO archive_hidden_events (event_id) SELECT id FROM events WHERE is_public = 0")
        conn.execute("INSERT OR IGNORE INTO archive_source_identity (id, problem_uid, href) SELECT id, problem_uid, href FROM sources WHERE problem_uid IS NOT NULL")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        if columns and "closed" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN closed INTEGER NOT NULL DEFAULT 0")
        appeal_columns = {row["name"] for row in conn.execute("PRAGMA table_info(appeals)")}
        if "review_reason" not in appeal_columns:
            conn.execute("ALTER TABLE appeals ADD COLUMN review_reason TEXT")
        if "reviewed_at" not in appeal_columns:
            conn.execute("ALTER TABLE appeals ADD COLUMN reviewed_at TEXT")
        decision_columns = {row["name"] for row in conn.execute("PRAGMA table_info(decisions)")}
        if "restriction_enabled" not in decision_columns:
            conn.execute("ALTER TABLE decisions ADD COLUMN restriction_enabled INTEGER NOT NULL DEFAULT 0")
        probe = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'fts_probe'"
        ).fetchone()[0]
        if not probe:
            conn.execute("CREATE VIRTUAL TABLE fts_probe USING fts5(x, tokenize = 'trigram')")
            conn.execute("DROP TABLE fts_probe")
        from site_app.polls import ensure_schema as ensure_poll_schema
        ensure_poll_schema(conn)
        from site_app.annual_review import ensure_schema as ensure_annual_review_schema
        ensure_annual_review_schema(conn)
        from site_app.messages import ensure_schema as ensure_message_schema
        ensure_message_schema(conn)
        conn.commit()


_LEGACY_ATTACHMENT_DDL = """CREATE TABLE attachments (
  id TEXT PRIMARY KEY, topic_id INTEGER NOT NULL, post_number INTEGER NOT NULL, name TEXT NOT NULL,
  media_type TEXT NOT NULL CHECK (media_type IN ('image/png', 'application/pdf')),
  content BLOB NOT NULL CHECK (length(content) <= 2097152),
  state TEXT NOT NULL CHECK (state IN ('published', 'withdrawn')),
  FOREIGN KEY (topic_id, post_number) REFERENCES posts(topic_id, post_number))"""
_LEGACY_UPLOAD_DDL = """CREATE TABLE attachment_uploads (
  id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, intent_id TEXT NOT NULL, body_hash TEXT NOT NULL,
  content BLOB CHECK (content IS NULL OR length(content) <= 2097152), created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL, consumed_topic INTEGER, consumed_post INTEGER, UNIQUE (actor_id, intent_id))"""


def _attachment_ddl_signature(sql: str) -> str:
    """Ignore SQL formatting and identifier quotes, preserving literal values."""
    result = []
    quoted = False
    i = 0
    while i < len(sql):
        char = sql[i]
        if char == "'":
            result.append(char)
            if quoted and i + 1 < len(sql) and sql[i + 1] == "'":
                result.append("'")
                i += 2
                continue
            quoted = not quoted
        elif quoted:
            result.append(char)
        elif char in '"`':
            end = sql.find(char, i + 1)
            if end < 0:
                return ''
            identifier = sql[i + 1:end]
            if identifier and all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_' for c in identifier):
                result.append(identifier.lower())
            else:
                result.append(char + identifier + char)
            i = end
        elif not char.isspace():
            result.append(char.lower())
        i += 1
    return ''.join(result).replace('createtableifnotexists', 'createtable', 1)


def _attachment_table_ddl(conn: sqlite3.Connection, name: str) -> str:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return _attachment_ddl_signature(row['sql']) if row and row['sql'] else ''


def _current_attachment_ddl(name: str) -> str:
    start = SCHEMA.index('CREATE TABLE IF NOT EXISTS ' + name + ' (')
    end = SCHEMA.index('\n);', start) + 2
    return _attachment_ddl_signature(SCHEMA[start:end])


def _check_current_attachment_tables(conn: sqlite3.Connection) -> None:
    if any(_attachment_table_ddl(conn, name) != _current_attachment_ddl(name)
           for name in ('attachments', 'attachment_uploads')):
        raise RuntimeError('附件表结构与当前版本不一致，已停止升级并保留原数据。')


def _upgrade_attachment_tables(conn: sqlite3.Connection) -> None:
    """Upgrade the original 2 MB attachment tables without dropping custom schema."""
    columns = {row['name'] for row in conn.execute('PRAGMA table_info(attachment_uploads)')}
    if {'name', 'media_type'} <= columns:
        _check_current_attachment_tables(conn)
        return
    conn.execute('BEGIN IMMEDIATE')
    columns = {row['name'] for row in conn.execute('PRAGMA table_info(attachment_uploads)')}
    if {'name', 'media_type'} <= columns:
        _check_current_attachment_tables(conn)
        return
    expected_uploads = {'id', 'actor_id', 'intent_id', 'body_hash', 'content', 'created_at', 'expires_at', 'consumed_topic', 'consumed_post'}
    expected_files = {'id', 'topic_id', 'post_number', 'name', 'media_type', 'content', 'state'}
    if columns != expected_uploads or {row['name'] for row in conn.execute('PRAGMA table_info(attachments)')} != expected_files:
        raise RuntimeError('附件表结构与旧版不一致，无法自动迁移。')
    legacy_file = _attachment_ddl_signature(_LEGACY_ATTACHMENT_DDL)
    legacy_without_state_check = _attachment_ddl_signature(
        _LEGACY_ATTACHMENT_DDL.replace(" CHECK (state IN ('published', 'withdrawn'))", ''))
    if (_attachment_table_ddl(conn, 'attachments') not in {legacy_file, legacy_without_state_check}
            or _attachment_table_ddl(conn, 'attachment_uploads') != _attachment_ddl_signature(_LEGACY_UPLOAD_DDL)):
        raise RuntimeError('附件旧表含有无法确认的约束或定义，已停止迁移并保留原数据。')
    custom = conn.execute("SELECT name FROM sqlite_master WHERE tbl_name IN ('attachments','attachment_uploads') "
                          "AND type IN ('index','trigger') AND sql IS NOT NULL").fetchall()
    if custom:
        raise RuntimeError('附件表包含自定义索引或触发器，无法自动迁移。')
    for table in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        name = table['name']
        escaped = name.replace('"', '""')
        if any(row['table'] in {'attachments', 'attachment_uploads'}
               for row in conn.execute(f'PRAGMA foreign_key_list("{escaped}")')):
            raise RuntimeError('附件表被其他表引用，无法自动迁移。')
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name IN ('attachments_l178_new','attachment_uploads_l178_new')").fetchone():
        raise RuntimeError('附件迁移临时表已存在，无法自动迁移。')
    conn.execute("""CREATE TABLE attachments_l178_new (
      id TEXT PRIMARY KEY, topic_id INTEGER NOT NULL, post_number INTEGER NOT NULL, name TEXT NOT NULL,
      media_type TEXT NOT NULL CHECK (media_type IN ('image/png', 'image/jpeg', 'image/webp', 'image/gif',
        'application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'text/plain', 'application/zip')),
      content BLOB NOT NULL CHECK (length(content) <= 20971520),
      state TEXT NOT NULL CHECK (state IN ('published', 'withdrawn')),
      FOREIGN KEY (topic_id, post_number) REFERENCES posts(topic_id, post_number))""")
    conn.execute("INSERT INTO attachments_l178_new SELECT id, topic_id, post_number, name, media_type, content, state FROM attachments")
    conn.execute("""CREATE TABLE attachment_uploads_l178_new (
      id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, intent_id TEXT NOT NULL, body_hash TEXT NOT NULL,
      content BLOB CHECK (content IS NULL OR length(content) <= 20971520), name TEXT,
      media_type TEXT NOT NULL DEFAULT 'image/png', created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
      consumed_topic INTEGER, consumed_post INTEGER, UNIQUE (actor_id, intent_id))""")
    conn.execute("""INSERT INTO attachment_uploads_l178_new
      (id,actor_id,intent_id,body_hash,content,created_at,expires_at,consumed_topic,consumed_post)
      SELECT id,actor_id,intent_id,body_hash,content,created_at,expires_at,consumed_topic,consumed_post FROM attachment_uploads""")
    conn.execute('DROP TABLE attachments')
    conn.execute('ALTER TABLE attachments_l178_new RENAME TO attachments')
    conn.execute('DROP TABLE attachment_uploads')
    conn.execute('ALTER TABLE attachment_uploads_l178_new RENAME TO attachment_uploads')
    if conn.execute('PRAGMA foreign_key_check(attachments)').fetchone():
        raise RuntimeError('附件旧数据存在无效的楼层引用，迁移已回滚。')


def _recover_editor_events(conn: sqlite3.Connection) -> None:
    """Recover only events still identifiable from their original write receipt."""
    imported_ids: set[str] = set()
    for row in conn.execute("""SELECT s.body_json FROM archive_snapshot s JOIN archive_active a ON a.batch_id = s.batch_id
                                WHERE s.kind = 'problem' AND s.withdrawn = 0"""):
        try:
            imported_ids.update(event["id"] for event in json.loads(row["body_json"]).get("events", []) if event.get("id"))
        except (ValueError, TypeError, KeyError):
            continue
    for row in conn.execute("SELECT actor_id, response_json FROM intents WHERE action = 'add-event'"):
        try:
            receipt = json.loads(row["response_json"])
            event_id, uid = receipt["eventId"], receipt["problemUid"]
        except (ValueError, TypeError, KeyError):
            continue
        if event_id in imported_ids:
            continue
        conn.execute("""INSERT OR IGNORE INTO archive_editor_events
                        SELECT e.* FROM events e JOIN users u ON u.handle = e.contributor_handle
                        WHERE e.id = ? AND e.problem_uid = ? AND u.forum_user_id = ?""",
                     (event_id, uid, row["actor_id"]))


def hash_password(password: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}${digest.hex()}"


def seed_demo(conn: sqlite3.Connection, *, reset: bool = False) -> None:
    if reset:
        _clear(conn)
    elif conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    data = build_demo()
    for user in data["users"]:
        conn.execute(
            """
            INSERT INTO users (
              forum_user_id, handle, email, password_hash, nickname, bio,
              research_areas, campus_eligible, campus_badge_visible, email_verified,
              roles, trust_base, private_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["forum_user_id"],
                user["handle"],
                user["email"],
                hash_password(data["password"], user["forum_user_id"]),
                user["nickname"],
                user["bio"],
                json.dumps(user["research_areas"], ensure_ascii=False),
                user["campus_eligible"],
                user["campus_badge_visible"],
                user["email_verified"],
                json.dumps(user["roles"]),
                user["trust_base"],
                user["private_note"],
            ),
        )
    for row in data["communities"]:
        conn.execute(
            """
            INSERT INTO communities (
              id, slug, group_name, name, description, forum_category_id, visibility,
              topic_premod, reply_premod, pinned_topic_ids
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"],
                row["slug"],
                row["group_name"],
                row["name"],
                row["description"],
                row["forum_category_id"],
                row["visibility"],
                row["topic_premod"],
                row["reply_premod"],
                json.dumps(row["pinned_topic_ids"]),
            ),
        )
    for row in data["problems"]:
        conn.execute(
            """
            INSERT INTO problems (
              problem_uid, title, statement, assumptions, overall_status, scope_kind,
              parent_uid, classifications
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["problem_uid"],
                row["title"],
                row["statement"],
                row["assumptions"],
                row["overall_status"],
                row["scope_kind"],
                row["parent_uid"],
                json.dumps(row["classifications"]),
            ),
        )
    for row in data["aliases"]:
        conn.execute(
            "INSERT INTO problem_aliases (alias, problem_uid) VALUES (?, ?)",
            (row["alias"], row["problem_uid"]),
        )
    for row in data["sources"]:
        conn.execute(
            "INSERT INTO sources (id, problem_uid, title, locator, href) VALUES (?, ?, ?, ?, ?)",
            (row["id"], row["problem_uid"], row["title"], row["locator"], row["href"]),
        )
    for row in data["events"]:
        conn.execute(
            """
            INSERT INTO events (
              id, problem_uid, event_type, occurred_on, date_precision, scope, statement_ref,
              source_title, source_href, verification_status, supersedes_id, contributor_handle,
              affects_overall, is_public
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"],
                row["problem_uid"],
                row["event_type"],
                row["occurred_on"],
                row["date_precision"],
                row["scope"],
                row["statement_ref"],
                row["source_title"],
                row["source_href"],
                row["verification_status"],
                row["supersedes_id"],
                row["contributor_handle"],
                row["affects_overall"],
                row["is_public"],
            ),
        )
    for row in data["topics"]:
        conn.execute(
            """
            INSERT INTO topics (
              id, community_id, title, author_id, state, visibility, published_at,
              last_public_activity_at, views, views_known, reply_count, like_count,
              version, intent_id, private_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"],
                row["community_id"],
                row["title"],
                row["author_id"],
                row["state"],
                row["visibility"],
                row["published_at"],
                row["last_public_activity_at"],
                row["views"],
                row["views_known"],
                row["replies"],
                row["likes"],
                row["version"],
                row["intent_id"],
                row["private_note"],
            ),
        )
    for row in data["posts"]:
        conn.execute(
            """
            INSERT INTO posts (
              id, topic_id, post_number, author_id, source_markdown, state, created_at,
              quote_topic_id, quote_post_number, quote_excerpt, version, intent_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"],
                row["topic_id"],
                row["post_number"],
                row["author_id"],
                row["source_markdown"],
                row["state"],
                row["created_at"],
                row["quote_topic_id"],
                row["quote_post_number"],
                row["quote_excerpt"],
                row["version"],
                row["intent_id"],
            ),
        )
    for row in data["news"]:
        conn.execute(
            """
            INSERT INTO news (
              id, slug, title, summary, body, source_name, source_url, byline, published_at,
              state, image_url, problem_uids, topic_id, post_number
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"],
                row["slug"],
                row["title"],
                row["summary"],
                row["body"],
                row["source_name"],
                row["source_url"],
                row["byline"],
                row["published_at"],
                row["state"],
                row["image_url"],
                json.dumps(row["problem_uids"]),
                row["topic_id"],
                row["post_number"],
            ),
        )
    for row in data["cards"]:
        conn.execute(
            "INSERT INTO cards (card_uid, problem_uid, isolation_reason) VALUES (?, ?, ?)",
            (row["card_uid"], row["problem_uid"], row["isolation_reason"]),
        )
    for row in data["links"]:
        conn.execute(
            "INSERT INTO topic_problems (problem_uid, topic_id, post_number) VALUES (?, ?, ?)",
            (row["problem_uid"], row["topic_id"], row["post_number"]),
        )
    attachment_dir = Path(__file__).resolve().parent / "demo_attachments"
    for attachment_id, name, media_type, file_name in DEMO_ATTACHMENTS:
        conn.execute(
            "INSERT INTO attachments (id, topic_id, post_number, name, media_type, content, state) VALUES (?, 102, 3, ?, ?, ?, 'published')",
            (attachment_id, name, media_type, (attachment_dir / file_name).read_bytes()),
        )
    conn.execute(
        "INSERT INTO meta (key, value) VALUES ('stats_as_of', ?), ('identity_backend', 'local-demo')",
        (data["as_of"],),
    )
    reindex(conn)
    conn.commit()


def reindex_topic(conn: sqlite3.Connection, topic_id: int) -> None:
    """Refresh one discussion search document within the caller's transaction."""
    key = f'discussion:{topic_id}'
    conn.execute('DELETE FROM search_doc WHERE doc_key=?', (key,))
    conn.execute('DELETE FROM search_fts WHERE doc_key=?', (key,))
    topic = conn.execute("SELECT t.title,t.published_at FROM topics t JOIN communities c ON c.id=t.community_id "
                         "WHERE t.id=? AND t.state='published' AND t.visibility='public' AND c.visibility='public'", (topic_id,)).fetchone()
    if topic is None:
        return
    opening = conn.execute("SELECT source_markdown FROM posts WHERE topic_id=? AND post_number=1 AND state='published'", (topic_id,)).fetchone()
    body = visible_post_source(conn, opening['source_markdown'], False, topic_id, 1) if opening else ''
    title = normalize_query(topic['title'])
    normalized_body = normalize_query(body)
    conn.execute('INSERT INTO search_doc (doc_key,kind,entity_id,title,normalized_title,body,published_at) VALUES (?,\'discussion\',?,?,?,?,?)',
                 (key, str(topic_id), topic['title'], title, normalized_body, topic['published_at'] or ''))
    conn.execute('INSERT INTO search_fts (doc_key,title,body) VALUES (?,?,?)', (key, title, normalized_body))


def reindex(conn: sqlite3.Connection) -> None:
    from site_app.trial_editions import current, installed, reindex_edition

    trial = installed(conn)
    conn.execute("DELETE FROM search_doc")
    conn.execute("DELETE FROM search_fts")
    docs: list[tuple] = []
    for row in conn.execute("SELECT problem_uid, title, statement, assumptions FROM problems"):
        if trial:
            edition = current(conn, row['problem_uid'])
            if edition:
                reindex_edition(conn, row['problem_uid'], edition['title'], edition['markdown'], update_fts=False)
            continue
        alias_rows = conn.execute(
            "SELECT alias FROM problem_aliases WHERE problem_uid = ?",
            (row["problem_uid"],),
        ).fetchall()
        aliases = " ".join(item["alias"] for item in alias_rows)
        body = " ".join(part for part in (row["statement"], row["assumptions"], aliases) if part)
        title = f"{row['title']} {aliases}".strip()
        docs.append(("problem", row["problem_uid"], title, body, "2026-11-24T00:00:00Z"))
    for row in conn.execute(
        """
        SELECT id, title, summary, body, published_at FROM news
        WHERE state = 'published' AND COALESCE(source_name, '') != '' AND COALESCE(source_url, '') != ''
        """
    ):
        docs.append(
            ("news", row["id"], row["title"], f"{row['summary']} {row['body']}", row["published_at"])
        )
    for row in conn.execute(
        """
        SELECT t.id, t.title, t.published_at
        FROM topics t
        JOIN communities c ON c.id = t.community_id
        WHERE t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
        """
    ):
        opening = conn.execute(
            """
            SELECT source_markdown FROM posts
            WHERE topic_id = ? AND post_number = 1 AND state = 'published'
            """,
            (row["id"],),
        ).fetchone()
        body = visible_post_source(conn, opening["source_markdown"], False, row['id'], 1) if opening else ""
        docs.append(("discussion", str(row["id"]), row["title"], body, row["published_at"] or ""))
    if trial:
        conn.execute('INSERT INTO search_fts(doc_key,title,body) SELECT doc_key,normalized_title,body FROM search_doc')
    for kind, entity_id, title, body, published in docs:
        key = f"{kind}:{entity_id}"
        conn.execute(
            """
            INSERT INTO search_doc (doc_key, kind, entity_id, title, normalized_title, body, published_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (key, kind, entity_id, title, normalize_query(title), normalize_query(body), published),
        )
        conn.execute(
            "INSERT INTO search_fts (doc_key, title, body) VALUES (?, ?, ?)",
            (key, normalize_query(title), normalize_query(body)),
        )


def _clear(conn: sqlite3.Connection) -> None:
    for name in (
        "topic_bookmarks",
        "bookmark_groups",
        "community_follows",
        "user_follows",
        "follower_disclosure",
        "topic_taxonomy",
        "taxonomy_terms",
        "likes",
        "dm_preferences",
        "dm_reports",
        "dm_messages",
        "dm_participants",
        "dm_conversations",
        "notifications",
        "blocks",
        "appeals",
        "ledger",
        "decisions",
        "reports",
        "intents",
        "campus_auth_events",
        "campus_login_windows",
        "email_tokens",
        "sessions",
        "account_closures",
        "list_snapshot",
        "archive_topic_link_changes",
        "archive_topic_link_state",
        "archive_editor_topic_links",
        "topic_problems",
        "attachment_uploads",
        "attachments",
        "posts",
        "topics",
        "news",
        "events",
        "archive_editor_events",
        "archive_withdrawn",
        "archive_hidden_events",
        "archive_imported_retractions",
        "archive_source_identity",
        "sources",
        "problem_aliases",
        "cards",
        "problems",
        "problem_external_status",
        "communities",
        "users",
        "archive_snapshot",
        "archive_active",
        "archive_batch",
        "meta",
        "search_doc",
    ):
        conn.execute(f"DELETE FROM {name}")
    conn.execute("DELETE FROM search_fts")
