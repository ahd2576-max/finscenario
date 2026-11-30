# FINSCENARIO · 뉴스와 AI 대화

GNews에서 수집한 한국어 경제·시사 기사를 읽고, 기사마다 AI에게 후속 질문을 할 수 있습니다. 답변은 기사 제목, 요약, 수집한 본문을 참고합니다. 대화는 현재 브라우저에 저장되고, 하이라이트·메모·확인한 키워드는 쿠키로 구분해 `backend/data/learning.sqlite3`에 저장됩니다.

## 로컬 실행

팀원은 아래 명령으로 공유 브랜치를 받습니다. 로컬 실행에는 Python 3.12와 Node.js 22.12 이상을 권장합니다.

```powershell
git clone --branch feature/news-debate-cards https://github.com/ahd2576-max/finscenario.git
cd finscenario/finscenario-web
```

AI 기능을 사용하려면 저장소 루트의 `.env`에 본인의 `OPENAI_API_KEY`를 설정합니다. 아래 명령은 `finscenario-web` 폴더에서 실행합니다.

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:FINSCENARIO_ENV_FILE = '..\.env'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

[http://127.0.0.1:8000/](http://127.0.0.1:8000/)에서 확인합니다. AI 대화는 서버 환경 변수 `OPENAI_API_KEY` 또는 `FINSCENARIO_ENV_FILE`이 가리키는 파일에서 키를 읽습니다. 기본 모델은 `gpt-4.1-mini`이며 `FINSCENARIO_CHAT_MODEL`로 바꿀 수 있습니다.

## GNews 갱신

GitHub Actions는 한국시간 오전 9시에 전날의 한국어 경제·시사 기사를 수집합니다. 무료 플랜의 지연으로 일부 기사가 늦게 제공될 수 있습니다. 새 편집판이 배포 환경에 동기화되면 브라우저가 자동으로 반영합니다.

기사 상세 화면은 제목, 기사 요약, 기사 원문 순으로 표시합니다. GNews의 `title`, `description`, `content`, `source.name`, `url`은 편집판의 `title`, `description`, `content`, `source`, `url`에 저장됩니다. 무료 플랜의 `content`는 잘린 미리보기입니다.

FastAPI는 시작할 때와 편집판이 바뀔 때 새 기사와 수정된 기사를 처리합니다. GNews 전문이 없으면 공개 원문 URL에서 한 번 본문을 추출합니다. 본문 문단과 AI 요약, 처리 결과는 SQLite에 저장되며 상세 화면은 저장된 결과를 읽습니다. 추출에 실패하면 GNews 설명과 원문 링크를 표시합니다. 기본 DB는 `backend/data/news-articles.sqlite3`이고, 배포 시에는 `FINSCENARIO_ARTICLE_DB`로 영속 저장소 경로를 지정할 수 있습니다.

### API 키 설정

1. [GNews에 가입](https://gnews.io/register)하고 대시보드에서 API 키를 발급받습니다.
2. GitHub 저장소의 **Settings → Secrets and variables → Actions → New repository secret**에서 이름을 `GNEWS_API_KEY`로, 값은 발급받은 키로 저장합니다. 키를 코드나 커밋에 넣지 마세요.
3. 저장소 기본 브랜치에 워크플로를 올린 뒤 **Actions → Morning GNews update → Run workflow**로 최초 수집을 실행합니다. 수집 결과는 `backend/data/news.json`에 반영됩니다. 커밋 권한 오류가 나면 **Settings → Actions → General → Workflow permissions**에서 쓰기 권한을 허용하세요.

수동으로 수집하려면 `finscenario-web` 폴더에서 PowerShell로 실행합니다.

```powershell
$env:GNEWS_API_KEY = "발급받은 키"
python -m backend.collect_news
Remove-Item Env:GNEWS_API_KEY
```

저장소 루트에 `GNEWS_API_KEY`를 설정한 경우에는 `finscenario-web` 폴더에서 `python -m backend.collect_news --env-file ..\.env`로 같은 작업을 실행할 수 있습니다.

수집기는 GNews의 `business`와 `general` 헤드라인을 각각 한국어·한국 설정으로 요청해 중복을 제거하고 최신순으로 최대 10건을 저장합니다. 한 요청이라도 실패하거나 유효한 기사가 없으면 기존 편집판을 유지합니다.
