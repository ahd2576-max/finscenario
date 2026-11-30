import json
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, StrictBool, StrictInt, model_validator

from .issues import EDITION, EXAMPLES, IMPACT_GUIDE
from .news import read_news


BASE = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("FINSCENARIO_DB", BASE / "data" / "learning.sqlite3"))
FRONTEND = BASE.parent / "frontend" / "dist"
COOKIE = "finscenario_learner"
ISSUES = {issue["id"]: issue for issue in EDITION["issues"]}
SEED_VOTES = (14, 21, 9)
EvidenceType = Literal["공식 통계", "언론 보도", "전문가 의견", "경제적 인과관계", "논리적 추론", "개인 경험"]
Scenario = Annotated[StrictInt, Field(ge=0, le=2)]
Claim = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Evidence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)]


class Flag(BaseModel):
    active: StrictBool


class Ballot(BaseModel):
    model_config = ConfigDict(strict=True)
    scenario: Scenario


class Opinion(BaseModel):
    model_config = ConfigDict(strict=True)
    scenario: Scenario | Literal["new"]
    claim: Claim
    evidence: Evidence
    type: EvidenceType
    source: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    external: bool = False
    risk: Notes = ""
    condition: Notes = ""
    change: Notes = ""
    parent: Annotated[str, StringConstraints(max_length=64)] | None = None

    @model_validator(mode="after")
    def verify_source(self):
        if self.external or self.source:
            try:
                parsed = urlsplit(self.source)
                valid = (
                    parsed.scheme in ("http", "https") and parsed.hostname
                    and "\\" not in self.source
                    and not any(char.isspace() or ord(char) < 32 for char in self.source)
                )
                parsed.port
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("자료 출처에 올바른 HTTP 또는 HTTPS 주소를 입력해 주세요.")
        return self


def sample_post(issue_id):
    scenario, claim, evidence, change = EXAMPLES[issue_id]
    return {"id": f"sample-{issue_id}", "scenario": scenario, "claim": claim,
            "evidence": evidence, "change": change, "type": "경제적 인과관계", "example": True}


def issue_details(issue):
    issue_id = issue["id"]
    return {**issue, "impact": IMPACT_GUIDE[issue_id], "sample": sample_post(issue_id)}


def empty_activity():
    return {"saved": [], "read": [], "votes": {}, "closed": [], "posts": {}, "helpful": []}


def view(activity):
    counts = {
        issue_id: [seed + (activity["votes"].get(issue_id) == index)
                   for index, seed in enumerate(SEED_VOTES)]
        for issue_id in ISSUES
    }
    return {**activity, "counts": counts}


def read_activity(connection, learner):
    row = connection.execute("SELECT activity FROM learners WHERE id = ?", (learner,)).fetchone()
    return json.loads(row[0]) if row else None


def update_activity(learner, change):
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        activity = read_activity(connection, learner)
        if activity is None:
            raise HTTPException(401, "페이지를 새로고침해 학습을 시작해 주세요.")
        change(activity)
        connection.execute("UPDATE learners SET activity = ? WHERE id = ?", (json.dumps(activity), learner))
    return view(activity)


def require_learner(finscenario_learner: Annotated[str | None, Cookie(max_length=64)] = None):
    if not finscenario_learner:
        raise HTTPException(401, "페이지를 새로고침해 학습을 시작해 주세요.")
    return finscenario_learner


def require_issue(issue_id: str):
    if issue_id not in ISSUES:
        raise HTTPException(404, "이슈를 찾을 수 없습니다.")
    return issue_id


def set_flag(items, value, active):
    if active and value not in items:
        items.append(value)
    if not active and value in items:
        items.remove(value)


def post_exists(activity, issue_id, post_id):
    return (post_id == f"sample-{issue_id}"
            or any(post["id"] == post_id for post in activity["posts"].get(issue_id, [])))


@asynccontextmanager
async def lifespan(app):
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS learners (id TEXT PRIMARY KEY, activity TEXT NOT NULL)")
    yield


app = FastAPI(title="FINSCENARIO API", lifespan=lifespan)
api = APIRouter(prefix="/api")
Learner = Annotated[str, Depends(require_learner)]
IssueId = Annotated[str, Depends(require_issue)]


@api.get("/bootstrap")
def bootstrap(response: Response, finscenario_learner: Annotated[str | None, Cookie(max_length=64)] = None):
    with closing(sqlite3.connect(DATABASE)) as connection, connection:
        activity = read_activity(connection, finscenario_learner)
        if activity is None:
            learner = secrets.token_urlsafe(32)
            activity = empty_activity()
            connection.execute("INSERT INTO learners VALUES (?, ?)", (learner, json.dumps(activity)))
            response.set_cookie(COOKIE, learner, httponly=True, samesite="lax", max_age=365 * 24 * 3600,
                                secure=os.environ.get("FINSCENARIO_SECURE_COOKIE") == "1")
    response.headers["Cache-Control"] = "no-store"
    return {"edition": {"date": EDITION["date"], "label": EDITION["label"]},
            "issues": [issue_details(issue) for issue in ISSUES.values()], "activity": view(activity)}


@api.get("/news")
def recent_news(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return read_news()


@api.put("/issues/{issue_id}/saved")
def save_issue(issue_id: IssueId, payload: Flag, learner: Learner):
    return update_activity(learner, lambda activity: set_flag(activity["saved"], issue_id, payload.active))


@api.put("/issues/{issue_id}/read")
def mark_read(issue_id: IssueId, payload: Flag, learner: Learner):
    return update_activity(learner, lambda activity: set_flag(activity["read"], issue_id, payload.active))


@api.put("/issues/{issue_id}/vote")
def vote(issue_id: IssueId, payload: Ballot, learner: Learner):
    def change(activity):
        if issue_id in activity["closed"]:
            raise HTTPException(409, "마감된 투표입니다.")
        activity["votes"][issue_id] = payload.scenario

    return update_activity(learner, change)


@api.put("/issues/{issue_id}/closed")
def set_closed(issue_id: IssueId, payload: Flag, learner: Learner):
    return update_activity(learner, lambda activity: set_flag(activity["closed"], issue_id, payload.active))


@api.post("/issues/{issue_id}/posts", status_code=201)
def create_post(issue_id: IssueId, payload: Opinion, learner: Learner):
    def change(activity):
        if payload.parent is not None and not post_exists(activity, issue_id, payload.parent):
            raise HTTPException(404, "반론 대상을 찾을 수 없습니다.")
        post = payload.model_dump(exclude={"external"})
        activity["posts"].setdefault(issue_id, []).insert(0, {"id": uuid4().hex, **post})

    return update_activity(learner, change)


@api.put("/issues/{issue_id}/posts/{post_id}/helpful")
def mark_helpful(issue_id: IssueId, post_id: str, payload: Flag, learner: Learner):
    def change(activity):
        if not post_exists(activity, issue_id, post_id):
            raise HTTPException(404, "의견을 찾을 수 없습니다.")
        set_flag(activity["helpful"], post_id, payload.active)

    return update_activity(learner, change)


app.include_router(api)

if (FRONTEND / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

if (FRONTEND / "images").is_dir():
    app.mount("/images", StaticFiles(directory=FRONTEND / "images"), name="images")


@app.get("/", include_in_schema=False)
def index():
    path = FRONTEND / "index.html"
    if not path.is_file():
        raise HTTPException(503, "React 화면을 먼저 빌드해 주세요. API 문서는 /docs에서 확인할 수 있습니다.")
    return FileResponse(path)
