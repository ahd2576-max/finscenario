import json
import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StringConstraints

from .reader_ai import LocalReader, ReaderBusy
from .reading_report import make_report


BASE = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("FINSCENARIO_DB", BASE / "data" / "learning.sqlite3"))
FRONTEND = BASE.parent / "frontend" / "dist"
NEWS_FILE = BASE / "data" / "news.json"
COOKIE = "finscenario_learner"
ARTICLE_ID = re.compile(r"[0-9a-f]{24}")
LEGACY_ISSUE = re.compile(r"news-([0-9a-f]{24})-[0-9a-f]{12}")
ReaderText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1600)]
reader = LocalReader()


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: ReaderText


class ReaderQuestion(BaseModel):
    question: ReaderText
    selection: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    history: list[ChatMessage] = Field(default_factory=list, max_length=6)
    pasted_text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64000)] = ""


class Flag(BaseModel):
    active: StrictBool


class ReportRequest(BaseModel):
    questions: list[ReaderText] = Field(default_factory=list, max_length=8)


def read_news():
    editions = []
    for path in (NEWS_FILE, NEWS_FILE.with_name("news.local.json")):
        try:
            edition = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            raise HTTPException(503, "뉴스 목록을 읽을 수 없습니다.") from None
        if not isinstance(edition, dict) or not isinstance(edition.get("articles"), list) or not isinstance(edition.get("collected_at"), str):
            raise HTTPException(503, "뉴스 목록 형식이 올바르지 않습니다.")
        editions.append(edition)
    if not editions:
        return {"provider": "GNews", "collected_at": None, "articles": []}
    # Both collectors emit Korean time. Prefer the local copy on a tie.
    return max(reversed(editions), key=lambda edition: edition["collected_at"])


def article_id(value):
    if ARTICLE_ID.fullmatch(value):
        return value
    match = LEGACY_ISSUE.fullmatch(value)
    return match.group(1) if match else None


def reading_activity(activity):
    return {
        field: list(dict.fromkeys(id for value in activity.get(field, []) if (id := article_id(value))))
        for field in ("saved", "read")
    }


def list_entry(article):
    return {**{key: article.get(key) for key in ("id", "category", "topic", "title", "source", "published_at", "image")},
            "body_available": bool(article.get("content") and not article.get("content_truncated"))}


def archive_current(connection, articles):
    current = {article["id"]: article for article in articles}
    stored = dict(connection.execute(
        "SELECT id, details FROM news_articles WHERE id IN (SELECT value FROM json_each(?))",
        (json.dumps(list(current)),),
    ))
    pending = []
    for id, article in current.items():
        saved = json.loads(stored[id]) if id in stored else {}
        if (not article.get("content") or article.get("content_truncated")) and saved.get("content"):
            if article["title"] == saved.get("title"):
                if not article.get("content") or not saved.get("content_truncated"):
                    article = {**article, **{field: saved.get(field) for field in ("content", "content_truncated", "content_source")}}
        details = json.dumps(article, ensure_ascii=False)
        if details != stored.get(id):
            pending.append((id, details))
    if pending:
        connection.executemany(
            "INSERT INTO news_articles VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET details = excluded.details",
            pending,
        )


def migrate_legacy_articles(connection):
    if not connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'news_issues'",
    ).fetchone():
        return
    rows = connection.execute(
        "SELECT old.id, old.details FROM news_issues AS old LEFT JOIN news_articles AS article "
        "ON article.id = substr(old.id, 6, 24) WHERE article.id IS NULL ORDER BY old.rowid DESC",
    ).fetchall()
    for old_id, details in rows:
        issue = json.loads(details)
        id = article_id(old_id)
        if id is None:
            continue
        source, url, _ = issue["source"]
        reported = next(iter(issue.get("facts", [])), "")
        description = reported.removeprefix(f"{source} 보도: ")
        article = {"id": id, "title": issue["title"], "category": issue["category"], "source": source,
                   "url": url, "description": "" if description == issue["title"] else description}
        connection.execute("INSERT OR IGNORE INTO news_articles VALUES (?, ?)", (id, json.dumps(article, ensure_ascii=False)))


def read_activity(connection, learner):
    row = connection.execute("SELECT activity FROM learners WHERE id = ?", (learner,)).fetchone()
    return json.loads(row[0]) if row else None


def require_learner(finscenario_learner: Annotated[str | None, Cookie(max_length=64)] = None):
    if not finscenario_learner:
        raise HTTPException(401, "페이지를 새로고침해 주세요.")
    return finscenario_learner


@asynccontextmanager
async def lifespan(app):
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS learners (id TEXT PRIMARY KEY, activity TEXT NOT NULL)")
        connection.execute("CREATE TABLE IF NOT EXISTS news_articles (id TEXT PRIMARY KEY, details TEXT NOT NULL)")
        migrate_legacy_articles(connection)
    try:
        yield
    finally:
        reader.stop()


app = FastAPI(title="FINSCENARIO API", lifespan=lifespan)
api = APIRouter(prefix="/api")
Learner = Annotated[str, Depends(require_learner)]


@api.get("/bootstrap")
def bootstrap(response: Response, finscenario_learner: Annotated[str | None, Cookie(max_length=64)] = None):
    news = read_news()
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        archive_current(connection, news["articles"])
        stored = read_activity(connection, finscenario_learner)
        if stored is None:
            learner = secrets.token_urlsafe(32)
            stored = {"saved": [], "read": []}
            connection.execute("INSERT INTO learners VALUES (?, ?)", (learner, json.dumps(stored)))
            response.set_cookie(COOKIE, learner, httponly=True, samesite="lax", max_age=365 * 24 * 3600,
                                secure=os.environ.get("FINSCENARIO_SECURE_COOKIE") == "1")
        activity = reading_activity(stored)
        past = (set(activity["saved"]) | set(activity["read"])) - {item["id"] for item in news["articles"]}
        archive = [list_entry(json.loads(details)) for (details,) in connection.execute(
            "SELECT details FROM news_articles WHERE id IN (SELECT value FROM json_each(?))",
            (json.dumps(sorted(past)),),
        )]
    response.headers["Cache-Control"] = "no-store"
    return {"news": {**news, "articles": [list_entry(item) for item in news["articles"]]},
            "archived_articles": archive, "activity": activity}


def get_article(id: str):
    if not ARTICLE_ID.fullmatch(id):
        raise HTTPException(404, "기사를 찾을 수 없습니다.")
    current = next((item for item in read_news()["articles"] if item["id"] == id), None)
    if current is not None and current.get("content") and not current.get("content_truncated"):
        return current
    with closing(sqlite3.connect(DATABASE)) as connection:
        row = connection.execute("SELECT details FROM news_articles WHERE id = ?", (id,)).fetchone()
    if row:
        archived = json.loads(row[0])
        if current is None or (archived.get("content") and archived.get("title") == current["title"]
                               and (not current.get("content") or not archived.get("content_truncated"))):
            return archived
    if current is not None:
        return current
    raise HTTPException(404, "기사를 찾을 수 없습니다.")


@api.get("/articles/{id}")
def article_details(id: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return get_article(id)


@api.put("/articles/{id}/{field}")
def update_activity(id: str, field: Literal["saved", "read"], payload: Flag, learner: Learner):
    article = get_article(id)
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        stored = read_activity(connection, learner)
        if stored is None:
            raise HTTPException(401, "페이지를 새로고침해 주세요.")
        archive_current(connection, [article])
        activity = reading_activity(stored)
        ids = activity[field]
        if payload.active and id not in ids:
            ids.append(id)
        if not payload.active and id in ids:
            ids.remove(id)
        connection.execute("UPDATE learners SET activity = ? WHERE id = ?", (json.dumps({**stored, **activity}), learner))
    return activity


@api.post("/articles/{id}/chat")
def explain_article(id: str, payload: ReaderQuestion, learner: Learner, response: Response):
    article = get_article(id)
    with closing(sqlite3.connect(DATABASE)) as connection:
        if read_activity(connection, learner) is None:
            raise HTTPException(401, "페이지를 새로고침해 주세요.")
    try:
        if payload.pasted_text:
            article = {**article, "content": payload.pasted_text, "content_truncated": False, "content_source": "pasted"}
        reply = reader.answer(article, payload.question, payload.selection,
                              [message.model_dump() for message in payload.history])
    except ReaderBusy as error:
        raise HTTPException(429, str(error)) from None
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from None
    response.headers["Cache-Control"] = "no-store"
    return {"answer": reply}


@api.post("/articles/{id}/reading-report")
def reading_report(id: str, payload: ReportRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return make_report(get_article(id), payload.questions)


app.include_router(api)

if (FRONTEND / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

if (FRONTEND / "images").is_dir():
    app.mount("/images", StaticFiles(directory=FRONTEND / "images"), name="images")


@app.get("/", include_in_schema=False)
def index():
    path = FRONTEND / "index.html"
    if not path.is_file():
        raise HTTPException(503, "React 화면을 먼저 빌드해 주세요.")
    return FileResponse(path)
