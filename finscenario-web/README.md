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

## 뉴스 출처와 수집

홈에서 [한국경제 공식 RSS](https://www.hankyung.com/feed)의 증권·경제·부동산 기사 중 최근 24시간 내 최신 기사 최대 5건을 표시합니다. [한국은행 공식 RSS](https://www.bok.or.kr/static/view/popup/rss_popup.html)의 통화정책·경제통계 보도자료는 최근 7일 이내 최신 5건을 별도 목록에 표시합니다. 각 항목에는 발행 기관, 발행 시각(KST), 원문 링크, RSS에 작성자가 있을 경우 작성자를 표시합니다. 마지막 수집 시각은 목록별로 표시합니다.

`backend` 폴더가 있는 위치에서 아래 명령으로 한 번 수집합니다.

```powershell
.\.venv\Scripts\python.exe -m backend.news
```

결과는 `backend/data/news.json`에 저장되며 `GET /api/news`가 제공합니다. 홈 화면은 열린 탭에서 15초마다 갱신을 확인하고, 다른 탭에서 돌아오면 바로 확인합니다. 수집에 실패하면 마지막 결과를 보존하고, 수집 후 24시간이 지나면 화면에 표시합니다.

배포 환경에서는 위 명령을 실행할 예약 작업과, 그 작업과 FastAPI가 함께 접근하는 저장 공간이 필요합니다. `FINSCENARIO_NEWS_FILE`을 설정하면 수집기와 API가 동일한 절대 경로를 사용합니다. 매일 편집판이면 하루 한 번 실행하고, 새 기사를 수시로 반영하려면 15~30분 간격부터 시작할 수 있습니다. 수집 실패 로그와 마지막 수집 시각을 확인할 수 있도록 설정합니다.

로컬 Windows에서 자동 갱신하려면 작업 스케줄러에 매일 오전 8시 59분(한국시간)으로 등록합니다. 작업 시작 위치에 프로젝트 폴더를 지정하고, 실행 파일은 `.venv\Scripts\pythonw.exe`의 절대 경로를, 인수는 `-B -m backend.news --log-file backend/data/news-task.log`를 사용합니다. 수집기와 FastAPI가 같은 PC에서 실행되면 기존 `backend/data/news.json`을 함께 사용합니다. 로그인한 사용자로 등록한 작업은 예약 시각에 Windows가 실행 중이고 사용자가 로그인해 있어야 실행됩니다.

## 학습 기록

- 이슈 조회는 `GET /api/bootstrap`에서 시작합니다. 저장, 읽음, 의견, 반론, 유용한 근거, 투표는 FastAPI가 검증하고 `backend/data/learning.sqlite3`에 저장합니다.
- 학습 기록은 브라우저 쿠키로 구분합니다. 같은 브라우저와 주소에서는 새로고침하거나 서버를 다시 시작해도 기록이 유지됩니다. 쿠키를 지우거나 다른 브라우저에서 접속하면 별도 기록이 생성됩니다.
- 토론 의견과 투표 결과는 브라우저별 시연 데이터입니다. 기본 득표는 예시이며, 각 브라우저의 투표 한 건이 그 브라우저의 결과에 반영됩니다.
