import json
import secrets
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from time import time
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, StringConstraints, model_validator


COOKIE = "finscenario_learner"
Color = Literal["yellow", "green"]
Memo = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class HighlightRange(BaseModel):
    paragraph: int = Field(ge=0, le=100000)
    start_offset: int = Field(ge=0, le=4000000)
    end_offset: int = Field(ge=1, le=4000000)
    quote: str = Field(min_length=1, max_length=4000)
    @model_validator(mode="after")
    def valid_range(self):
        if self.end_offset - self.start_offset != len(self.quote.encode("utf-16-le", errors="surrogatepass")) // 2:
            raise ValueError("Invalid text range")
        return self


class HighlightCreate(HighlightRange):
    color: Color
    memo: Memo = ""


class HighlightBatch(BaseModel):
    ranges: list[HighlightRange] = Field(min_length=1, max_length=50)
    color: Color
    memo: Memo = ""

    @model_validator(mode="after")
    def valid_group(self):
        if sum(item.end_offset - item.start_offset for item in self.ranges) > 4000:
            raise ValueError("The selection is too long")
        return self


class HighlightEdit(BaseModel):
    color: Color
    memo: Memo


class KeywordClick(BaseModel):
    keyword: Keyword


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class LearningStore:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS learners (id TEXT PRIMARY KEY, activity TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS article_highlights (
                    id TEXT PRIMARY KEY, group_id TEXT NOT NULL, learner_id TEXT NOT NULL, article_id TEXT NOT NULL,
                    paragraph INTEGER NOT NULL, start_offset INTEGER NOT NULL, end_offset INTEGER NOT NULL,
                    quote TEXT NOT NULL, color TEXT NOT NULL CHECK(color IN ('yellow', 'green')),
                    memo TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS article_highlights_owner
                    ON article_highlights(learner_id, article_id, paragraph, start_offset);
                CREATE TABLE IF NOT EXISTS article_keywords (
                    learner_id TEXT NOT NULL, article_id TEXT NOT NULL, keyword_key TEXT NOT NULL,
                    keyword TEXT NOT NULL, clicked_at TEXT NOT NULL,
                    PRIMARY KEY (learner_id, article_id, keyword_key)
                );
                CREATE TABLE IF NOT EXISTS article_recommendations (
                    article_id TEXT NOT NULL, revision TEXT NOT NULL, result TEXT, claim TEXT NOT NULL,
                    lease_until REAL NOT NULL, PRIMARY KEY (article_id, revision)
                );
                """)

    def learner(self, cookie):
        if not cookie or len(cookie) > 64:
            return None
        with self.connect() as connection:
            row = connection.execute("SELECT id FROM learners WHERE id = ?", (cookie,)).fetchone()
            return row["id"] if row else None

    def new_learner(self):
        learner = secrets.token_urlsafe(32)
        activity = {"saved": [], "read": [], "votes": {}, "closed": [], "posts": {}, "helpful": []}
        with self.connect() as connection:
            connection.execute("INSERT INTO learners VALUES (?, ?)", (learner, json.dumps(activity)))
        return learner

    def records(self, learner, article_id):
        with self.connect() as connection:
            highlights = connection.execute("""
                SELECT id, group_id, article_id, paragraph, start_offset, end_offset, quote, color, memo, created_at, updated_at
                FROM article_highlights WHERE learner_id = ? AND article_id = ?
                ORDER BY paragraph, start_offset, created_at
                """, (learner, article_id)).fetchall()
            keywords = connection.execute("""
                SELECT keyword FROM article_keywords WHERE learner_id = ? AND article_id = ?
                ORDER BY clicked_at, keyword_key
                """, (learner, article_id)).fetchall()
        return {"highlights": [dict(row) for row in highlights], "keywords": [row["keyword"] for row in keywords]}

    def add(self, learner, article_id, highlight):
        now = timestamp()
        group_id = uuid4().hex
        ranges = highlight.ranges if isinstance(highlight, HighlightBatch) else [highlight]
        with self.connect() as connection:
            connection.executemany("""
                INSERT INTO article_highlights (
                    id, group_id, learner_id, article_id, paragraph, start_offset, end_offset,
                    quote, color, memo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, [(uuid4().hex, group_id, learner, article_id, item.paragraph, item.start_offset,
                       item.end_offset, item.quote, highlight.color, highlight.memo, now, now) for item in ranges])

    def edit(self, learner, article_id, highlight_id, payload):
        with self.connect() as connection:
            return connection.execute("""
                UPDATE article_highlights SET color = ?, memo = ?, updated_at = ?
                WHERE learner_id = ? AND article_id = ?
                AND group_id = (SELECT group_id FROM article_highlights WHERE id = ?)
                """, (payload.color, payload.memo, timestamp(), learner, article_id, highlight_id)).rowcount > 0

    def remove(self, learner, article_id, highlight_id):
        with self.connect() as connection:
            return connection.execute(
                """DELETE FROM article_highlights WHERE learner_id = ? AND article_id = ?
                AND group_id = (SELECT group_id FROM article_highlights WHERE id = ?)""",
                (learner, article_id, highlight_id),
            ).rowcount > 0

    def click_keyword(self, learner, article_id, keyword):
        key = " ".join(unicodedata.normalize("NFKC", keyword).casefold().split())
        with self.connect() as connection:
            connection.execute("""
                INSERT OR IGNORE INTO article_keywords (learner_id, article_id, keyword_key, keyword, clicked_at)
                VALUES (?, ?, ?, ?, ?)
                """, (learner, article_id, key, keyword, timestamp()))

    def recommendation(self, article_id, revision):
        with self.connect() as connection:
            row = connection.execute("""
                SELECT result FROM article_recommendations WHERE article_id = ? AND revision = ?
                """, (article_id, revision)).fetchone()
        return json.loads(row["result"]) if row and row["result"] is not None else None

    def claim_recommendation(self, article_id, revision):
        token = uuid4().hex
        now = time()
        with self.connect() as connection:
            claimed = connection.execute("""
                INSERT INTO article_recommendations (article_id, revision, claim, lease_until) VALUES (?, ?, ?, ?)
                ON CONFLICT(article_id, revision) DO UPDATE SET claim = excluded.claim, lease_until = excluded.lease_until
                WHERE article_recommendations.result IS NULL AND article_recommendations.lease_until <= ?
                """, (article_id, revision, token, now + 45, now)).rowcount
        return token if claimed else None

    def save_recommendation(self, article_id, revision, token, result):
        with self.connect() as connection:
            connection.execute("""
                UPDATE article_recommendations SET result = ?, lease_until = 0
                WHERE article_id = ? AND revision = ? AND claim = ?
                """, (json.dumps(result, ensure_ascii=False), article_id, revision, token))

    def release_recommendation(self, article_id, revision, token):
        with self.connect() as connection:
            connection.execute("""
                UPDATE article_recommendations SET lease_until = 0
                WHERE article_id = ? AND revision = ? AND claim = ?
                """, (article_id, revision, token))
