# FINSCENARIO · React + FastAPI

경제 이슈 탐색, 시나리오 비교, 토론·투표, 파급효과 분석을 제공하는 학교 프로젝트입니다. React가 `/api`로 요청하면 Python FastAPI가 이슈와 학습 기록을 처리합니다.

## GitHub에서 내려받고 수정하기

```powershell
git clone --branch react-fastapi https://github.com/ahd2576-max/finscenario.git
cd finscenario\finscenario-web
```

처음 실행하기 전에 아래 **소스 수정 및 다시 빌드** 절의 React 빌드 명령을 실행합니다. 빌드가 끝나면 `cd ..`로 `finscenario-web` 폴더에 돌아와 **팀원용 실행** 절의 Python 명령을 실행합니다.

저장소 쓰기 권한이 있는 팀원은 `react-fastapi`에서 작업용 브랜치를 만들어 수정한 뒤, `react-fastapi`를 대상으로 Pull Request를 열면 됩니다. 쓰기 권한이 없는 팀원은 GitHub에서 저장소를 포크하고, 자신의 포크에 수정 사항을 푸시한 뒤 원본 `react-fastapi`로 Pull Request를 열 수 있습니다.

## 팀원용 실행

공유 ZIP을 풀고 `backend` 폴더가 있는 위치에서 PowerShell 명령을 실행합니다. 공유 ZIP에는 빌드된 React 화면이 포함되어 있어 이 단계에는 Python 3.10 이상이 필요합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

- 앱 주소는 `http://127.0.0.1:8000/`입니다.
- FastAPI 문서는 `http://127.0.0.1:8000/docs`에 있습니다.
- 실행을 종료하려면 PowerShell에서 `Ctrl+C`를 누릅니다.

## 소스 수정 및 다시 빌드

React 화면은 `frontend/src`, API는 `backend/main.py`, 이슈 콘텐츠는 `backend/issues.py`에 있습니다. 소스만 받은 경우 또는 React를 수정한 경우 Node.js 22.12 이상을 설치한 뒤 `frontend`에서 실행합니다.

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
```

빌드가 끝나면 프로젝트 최상위 폴더에서 FastAPI를 시작합니다. 서버가 이미 실행 중이면 다시 시작합니다. 화면을 수정하면서 확인할 때는 FastAPI를 8000번 포트에서 실행해 둔 상태에서 별도 PowerShell의 `frontend` 폴더에서 `npm.cmd run dev`를 실행합니다. Vite가 표시하는 로컬 주소로 접속하면 `/api` 요청이 FastAPI로 전달됩니다.

## 학습 기록

- 이슈 조회는 `GET /api/bootstrap`에서 시작합니다. 저장, 읽음, 의견, 반론, 유용한 근거, 투표는 FastAPI가 검증하고 `backend/data/learning.sqlite3`에 저장합니다.
- 학습 기록은 브라우저 쿠키로 구분합니다. 같은 브라우저와 주소에서는 새로고침하거나 서버를 다시 시작해도 기록이 유지됩니다. 쿠키를 지우거나 다른 브라우저에서 접속하면 별도 기록이 생성됩니다.
- 토론 의견과 투표 결과는 브라우저별 시연 데이터입니다. 기본 득표는 예시이며, 각 브라우저의 투표 한 건이 그 브라우저의 결과에 반영됩니다.

## 오늘의 뉴스 화두

홈 화면의 **오늘의 뉴스 화두**는 한국시간 기준 전날에 발행된 GNews의 한국어 경제·일반 헤드라인을 보여줍니다. 무료 플랜에는 12시간 지연이 있어 오전 9시 수집 시 전날 오후 9시 이후 기사가 빠질 수 있습니다. 기사 제목·소개·출처 링크를 표시합니다.

기사 제목과 소개에 따라 토론 질문과 세 가지 비교 시나리오를 만듭니다. 기사 카드에서 시나리오 비교와 토론·투표로 바로 이동할 수 있습니다. 뉴스와 연결된 학습 자료는 같은 편집판을 사용하며, 이전에 저장하거나 참여한 이슈는 **내 학습**에서 다시 열 수 있습니다.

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

상위 작업 폴더의 `.env`를 사용하는 로컬 설치에서는 `finscenario-web` 폴더에서 `python -m backend.collect_news --env-file ..\..\.env`로 같은 작업을 실행할 수 있습니다.

수집기는 GNews의 `business`와 `general` 헤드라인을 각각 한국어·한국 설정으로 요청해 중복을 제거하고 최신순으로 최대 10건을 저장합니다. 한 요청이라도 실패하거나 유효한 기사가 없으면 기존 편집판을 유지합니다.

기본 브랜치에 등록된 워크플로는 매일 **한국시간 오전 9시**를 목표로 실행합니다 (`00:00 UTC`). GitHub Actions 예약 작업은 부하에 따라 지연될 수 있습니다. 새 편집판은 저장소에 커밋되므로, 배포된 사이트에 반영하려면 호스팅 환경이 해당 저장소의 변경 사항을 다시 배포하거나 동기화해야 합니다.
