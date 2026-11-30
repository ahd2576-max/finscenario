# 한끼 뉴스

React 화면과 FastAPI로 전날의 한국어 뉴스를 읽고, **Ask me**에 단어나 문장의 의미를 질문할 수 있습니다. 데스크톱에서 질문창은 기사 오른쪽에 고정되고 작은 화면에서는 본문 아래에 표시됩니다. 기사 하단의 배경 리포트는 공개 참고 자료를 검색하고 대화에서 질문한 개념과 겹치지 않는 항목을 정리합니다. 로컬 수집기는 지원되는 언론사의 공개 페이지에서 본문을 읽어 요약 없이 표시합니다. 원문을 읽어 올 수 없는 기사에서는 언론사 링크로 이동한 뒤 본문을 복사해 이 화면에 붙여넣을 수 있습니다.

**내 메모**에서는 직접 메모를 쓸 수 있습니다. **본문 드래그 자동 저장**을 켜면 내 메모를 열고 본문에서 드래그한 문장이 기사의 메모에 추가됩니다. 자동 저장은 기본적으로 꺼져 있으며 메모는 이 브라우저에 기사별로 저장됩니다. **메모 파일로 저장**을 선택하면 현재 기사의 인용문과 직접 쓴 메모를 원문 정보와 함께 텍스트 파일로 내려받을 수 있습니다.

## 로컬 실행

Windows PowerShell에서 `finscenario-web` 폴더를 기준으로 실행합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Node.js 22.12 이상이 필요합니다. 화면은 `http://127.0.0.1:8000/`에서 열립니다. **내 학습**의 읽기·저장 기록은 브라우저별로 SQLite에 저장됩니다.

## Ask me

챗봇은 로컬 llama.cpp 서버와 Qwen3 모델을 사용합니다. 해당 프로젝트의 저장소 루트를 기준으로 아래 위치에 준비하면 첫 질문에 FastAPI가 모델을 실행합니다.

- [llama.cpp Windows CPU 릴리스](https://github.com/ggml-org/llama.cpp/releases)에서 받은 압축을 `.local-tools/reader-runtime/`에 풉니다.
- [Qwen3-4B Q4_K_M 모델](https://huggingface.co/Qwen/Qwen3-4B-GGUF) 파일을 `.local-tools/reader-model/qwen3-4b.gguf`에 둡니다. 가벼운 모델이 필요하면 [Qwen3-1.7B Q4_K_M 모델](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF)을 같은 폴더의 `qwen3-1.7b.gguf`로 사용할 수 있습니다.

질문과 답변은 페이지를 열어 둔 동안 유지되며 모델 호출에는 인터넷 연결이나 외부 API 키가 필요하지 않습니다.

## 뉴스 갱신

로컬에서는 `GNEWS_API_KEY`를 환경 변수로 설정하거나 키가 저장된 `.env` 파일을 지정해서 수집합니다. 아래 예시는 `.env`가 Git 저장소의 상위 작업 폴더에 있을 때 사용합니다.

```powershell
python -m backend.collect_news --env-file ..\..\.env
```

수집기는 한국시간 기준 전날의 경제 헤드라인에서 공식 언론사 도메인이 확인된 기사만 후보에 넣습니다. 공개 원문에서 짧거나 중복된 문단을 제외하고 5개 문단, 1,100자 이상을 확보한 기사 중 수치·통계·배경 설명이 풍부한 기사를 우선합니다. 하루 최대 10건을 `backend/data/news.local.json`에 저장하며 기준을 충족하는 기사가 없으면 마지막 편집판을 유지합니다. GNews 무료 플랜은 발행 기사 제공이 12시간 지연됩니다. [GNews 응답 형식](https://docs.gnews.io/json-response)

제목이 공직자나 기업 경영자 등 인물을 내세운 기사는 후보에서 제외합니다. 제도, 지표, 시장 변화가 중심인 기사는 인물이 근거 또는 배경으로 언급돼도 포함할 수 있습니다.

기존 목록의 공개 원문만 다시 읽으려면 `python -m backend.collect_news --refresh-body`를 사용합니다. 수집기는 접근 규칙과 유료 열람 제한을 확인하며, 이 PC에 저장된 본문을 유지합니다.

GitHub Actions는 저장소 시크릿 `GNEWS_API_KEY`를 사용합니다. 기본 브랜치에서 매일 오전 9시(KST)를 목표로 실행하고, 기사 본문 필드를 제외한 기사 정보를 `backend/data/news.json`에 커밋합니다. 배포 서버에서 본문까지 읽으려면 서버에서 로컬 수집기를 실행해 그 결과를 사용합니다.
