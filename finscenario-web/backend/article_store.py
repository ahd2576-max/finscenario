import json
import sqlite3
from contextlib import closing
from time import time
from uuid import uuid4


class ArticleStore:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS article_bodies (
                    article_id TEXT PRIMARY KEY,
                    revision TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending', 'success', 'failed')),
                    metadata TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    paragraphs TEXT NOT NULL DEFAULT '[]',
                    method TEXT,
                    failure TEXT,
                    lease_token TEXT,
                    lease_until REAL NOT NULL
                )
            """)

    def claim(self, metadata):
        token = uuid4().hex
        now = time()
        with closing(sqlite3.connect(self.path)) as connection, connection:
            claimed = connection.execute("""
                INSERT INTO article_bodies (article_id, revision, status, metadata, lease_token, lease_until)
                VALUES (?, ?, 'pending', ?, ?, ?)
                ON CONFLICT(article_id) DO UPDATE SET
                    revision = excluded.revision, status = 'pending', metadata = excluded.metadata,
                    summary = '', paragraphs = '[]', method = NULL, failure = NULL,
                    lease_token = excluded.lease_token, lease_until = excluded.lease_until
                WHERE article_bodies.revision <> excluded.revision
                   OR (article_bodies.status = 'pending' AND article_bodies.lease_until <= ?)
                """, (metadata["id"], metadata["revision"], json.dumps(metadata, ensure_ascii=False),
                      token, now + 90, now)).rowcount
        return token if claimed else None

    def finish(self, article_id, token, status, summary, paragraphs, method, failure):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""
                UPDATE article_bodies SET status = ?, summary = ?, paragraphs = ?, method = ?, failure = ?,
                    lease_token = NULL, lease_until = 0
                WHERE article_id = ? AND lease_token = ?
                """, (status, summary, json.dumps(paragraphs, ensure_ascii=False), method, failure, article_id, token))

    def release(self, article_id, token):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""
                UPDATE article_bodies SET lease_token = NULL, lease_until = 0
                WHERE article_id = ? AND lease_token = ?
                """, (article_id, token))

    def statuses(self, article_ids):
        if not article_ids:
            return {}
        slot = ",".join("?" for _ in article_ids)
        with closing(sqlite3.connect(self.path)) as connection:
            return {
                article_id: (revision, status)
                for article_id, revision, status in connection.execute(
                    f"SELECT article_id, revision, status FROM article_bodies WHERE article_id IN ({slot})",
                    article_ids,
                )
            }

    def get(self, article_id, revision):
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute("""
                SELECT status, summary, paragraphs, method, failure
                FROM article_bodies WHERE article_id = ? AND revision = ?
                """, (article_id, revision)).fetchone()
        if row is None:
            return None
        status, summary, paragraphs, method, failure = row
        return {"extraction_status": status, "summary": summary, "paragraphs": json.loads(paragraphs),
                "content_origin": method, "extraction_failure": failure}
