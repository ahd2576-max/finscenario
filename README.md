# FINSCENARIO

Python과 Streamlit으로 만든 학교 프로젝트용 경제 시나리오 학습 앱입니다.

## 실행

프로젝트 폴더에서 다음 명령을 실행합니다.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

브라우저에서 http://localhost:8501을 엽니다.

- 화면과 동작은 `app.py`에서 수정합니다.
- 이슈, 시나리오, 시연 의견과 파급효과 안내는 `issues.py`에서 수정합니다.
- 저장한 이슈, 학습 기록, 토론 의견과 투표는 사용자별 Streamlit 세션에 유지됩니다. 브라우저를 새로고침하거나 세션이 종료되면 기록이 초기화됩니다.
- 표에 표시되는 기본 득표는 시연용 데이터입니다. 사용자의 투표는 해당 세션에서만 합산됩니다.
