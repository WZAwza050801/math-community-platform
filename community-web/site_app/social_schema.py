"""Incremental tables for private follows and bookmarks."""

SOCIAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS community_follows (
  user_id TEXT NOT NULL REFERENCES users(forum_user_id),
  community_id TEXT NOT NULL REFERENCES communities(id),
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, community_id)
);
CREATE TABLE IF NOT EXISTS user_follows (
  user_id TEXT NOT NULL REFERENCES users(forum_user_id),
  target_id TEXT NOT NULL REFERENCES users(forum_user_id),
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, target_id),
  CHECK (user_id <> target_id)
);
CREATE TABLE IF NOT EXISTS bookmark_groups (
  user_id TEXT NOT NULL REFERENCES users(forum_user_id),
  id TEXT NOT NULL,
  name TEXT NOT NULL,
  name_key TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, id),
  UNIQUE (user_id, name_key)
);
CREATE TABLE IF NOT EXISTS topic_bookmarks (
  user_id TEXT NOT NULL,
  topic_id INTEGER NOT NULL REFERENCES topics(id),
  group_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, topic_id),
  FOREIGN KEY (user_id, group_id) REFERENCES bookmark_groups(user_id, id)
);
CREATE INDEX IF NOT EXISTS topic_bookmarks_group
ON topic_bookmarks(user_id, group_id, created_at DESC, topic_id);
"""
