"""Shared local discussion and vote records."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

DATABASE = Path(__file__).resolve().parent / "data" / "participation.sqlite3"


@contextmanager
def connection():
    with closing(sqlite3.connect(DATABASE, timeout=10)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS opinions (
                id INTEGER PRIMARY KEY, issue TEXT NOT NULL, content TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS votes (
                issue TEXT NOT NULL, voter TEXT NOT NULL, choice INTEGER NOT NULL,
                PRIMARY KEY (issue, voter)
            )
        """)
        yield db


def add_opinion(issue, opinion):
    with connection() as db:
        db.execute("INSERT INTO opinions (issue, content) VALUES (?, ?)",
                   (issue, json.dumps(opinion, ensure_ascii=False)))


def cast_vote(issue, voter, choice):
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO votes VALUES (?, ?, ?)", (issue, voter, choice))


def read_issue(issue, voter):
    with connection() as db:
        opinions = db.execute("SELECT content FROM opinions WHERE issue = ? ORDER BY id DESC", (issue,))
        counts = db.execute("SELECT choice, COUNT(*) FROM votes WHERE issue = ? GROUP BY choice", (issue,))
        vote = db.execute("SELECT choice FROM votes WHERE issue = ? AND voter = ?", (issue, voter)).fetchone()
        return [json.loads(row[0]) for row in opinions], dict(counts), vote[0] if vote else None
