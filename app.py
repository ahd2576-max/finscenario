"""FINSCENARIO Streamlit application."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import streamlit as st

from collect_news import KST, OUTPUT
from participation import add_opinion, cast_vote, read_issue

SCENARIOS = Path(__file__).resolve().parent / "data" / "scenarios.json"
EVIDENCE_TYPES = (
    "경제적 인과관계", "논리적 추론", "개인 경험", "공식 통계", "언론 보도", "전문가 의견",
)
EXTERNAL_EVIDENCE = {"공식 통계", "언론 보도", "전문가 의견"}


def is_web_url(value):
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not any(
            char.isspace() or char == "\\" for char in value
        )
    except ValueError:
        return False


def show_path(choice):
    stages = (
        ("내 생활", choice["life"]),
        ("같은 선택이 늘면", choice["group"]),
        ("연관 시장", choice["market"]),
    )
    for column, (heading, description) in zip(st.columns(3), stages):
        with column.container(border=True):
            st.markdown(f"**{heading}**")
            st.write(description)


def show_finance(scenario, issue_id):
    st.subheader(scenario["sector"])
    st.write(scenario["checkpoints"])
    st.link_button("DART 기업 공시 조회", "https://dart.fss.or.kr/")
    st.markdown("#### 가상 기업의 재무비율 계산")
    st.caption("교육용 가상 수치입니다. 동일한 기간의 값으로 바꿔 결과를 확인할 수 있습니다. 단위는 억 원입니다.")
    left, right = st.columns(2)
    assets = left.number_input("자산", min_value=0.0, value=1500.0, key=f"{issue_id}-assets")
    liabilities = right.number_input("부채", min_value=0.0, value=900.0, key=f"{issue_id}-liabilities")
    profit = left.number_input("영업이익", value=100.0, key=f"{issue_id}-profit")
    interest = right.number_input("이자비용", min_value=0.0, value=40.0, key=f"{issue_id}-interest")
    equity = assets - liabilities
    left.metric("부채비율", f"{liabilities / equity:.1%}" if equity > 0 else "평가 불가")
    right.metric("이자보상배율", f"{profit / interest:.1f}배" if interest > 0 else "평가 불가")
    left.caption("부채 ÷ 자기자본. 자기자본이 양수일 때 계산합니다.")
    right.caption("영업이익 ÷ 이자비용. 이자비용이 양수일 때 계산합니다.")


def show_discussion(issue_id, voter, labels, selected, closes_at):
    st.caption("근거와 투표 집계는 이 서버의 이용자에게 공유됩니다. 투표는 브라우저 탭 세션당 한 번입니다.")
    closed = closes_at is not None and datetime.now(KST) >= closes_at
    if closes_at:
        st.caption(f"투표 마감 · {closes_at.astimezone(KST):%Y-%m-%d %H:%M} KST")
    with st.form(f"opinion-{issue_id}"):
        position = st.selectbox("지지하는 선택", [*labels, "신규 대안"], index=selected)
        claim = st.text_input("핵심 주장", max_chars=160)
        reason = st.text_area("근거", max_chars=450)
        kind = st.selectbox("근거 유형", EVIDENCE_TYPES)
        source = st.text_input("출처 URL", placeholder="외부 자료를 인용할 때 입력")
        risks = st.text_area("예상 위험과 반론", max_chars=450)
        conditions = st.text_area("주장 성립 조건과 의견을 바꿀 조건", max_chars=450)
        submitted = st.form_submit_button("근거 저장", type="primary")

    if submitted:
        source = source.strip()
        if not claim.strip() or not reason.strip():
            st.error("핵심 주장과 근거를 입력해 주세요.")
        elif (source or kind in EXTERNAL_EVIDENCE) and not is_web_url(source):
            st.error("외부 자료의 HTTP 또는 HTTPS 출처 URL을 입력해 주세요.")
        else:
            add_opinion(issue_id, {
                "position": position, "claim": claim.strip(), "reason": reason.strip(),
                "kind": kind, "source": source, "risks": risks.strip(),
                "conditions": conditions.strip(),
            })
            st.success("근거를 저장했습니다.")

    opinions, _, my_vote = read_issue(issue_id, voter)
    for index, opinion in enumerate(opinions):
        with st.container(border=True):
            st.text(opinion["position"])
            st.text(opinion["claim"])
            st.text(opinion["reason"])
            st.caption(opinion["kind"])
            if opinion["risks"]:
                st.text("예상 위험과 반론")
                st.text(opinion["risks"])
            if opinion["conditions"]:
                st.text("성립 조건과 의견 변경 조건")
                st.text(opinion["conditions"])
            if opinion["source"]:
                st.link_button(f"근거 출처 {index + 1}", opinion["source"])

    st.markdown("#### 내 투표")
    if my_vote is not None:
        st.success(f"투표 완료 · {labels[my_vote]}")
    elif closed:
        st.info("투표가 마감되었습니다.")
    else:
        if st.button(f"{'AB'[selected]} 선택에 투표", key=f"vote-{issue_id}"):
            cast_vote(issue_id, voter, selected)
            st.rerun()


def show_results(issue_id, voter, labels, scenario, closes_at):
    st.button("집계 새로 읽기", key=f"results-{issue_id}")
    _, counts, _ = read_issue(issue_id, voter)
    total = sum(counts.values())
    if not total:
        st.info("아직 투표가 없습니다.")
        return

    closed = closes_at is not None and datetime.now(KST) >= closes_at
    st.caption(f"{'최종 집계' if closed else '진행 중 집계'} · 총 {total}표 · 득표율은 참여자의 선호를 나타냅니다.")
    for index, label in enumerate(labels):
        count = counts.get(index, 0)
        st.progress(count / total, text=f"{label} · {count}표 ({count / total:.1%})")
    leaders = [index for index, count in counts.items() if count == max(counts.values())]
    if len(leaders) > 1:
        st.info("공동 1위입니다. 시나리오 비교 탭에서 각 경로를 볼 수 있습니다.")
        return

    winner = leaders[0]
    st.subheader("선정 시나리오" if closed else "현재 최다 득표 시나리오")
    st.write(labels[winner])
    st.caption("선택이 확산되고 아래 조건이 충족되는 경우의 가상 경로입니다.")
    show_path(scenario["choices"][winner])
    st.markdown(f"**성립 조건** · {scenario['conditions']}")
    st.markdown(f"**다른 선택이 확산될 경우** · {scenario['choices'][1 - winner]['market']}")
    st.markdown(f"**사후 확인 지표** · {scenario['indicators']}")


def main():
    st.set_page_config(page_title="FINSCENARIO", layout="wide")
    st.title("FINSCENARIO")
    st.caption("경제 뉴스에서 시작하는 의사결정 실험")

    try:
        briefing = json.loads(OUTPUT.read_text(encoding="utf-8"))
        scenarios = json.loads(SCENARIOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st.error("편집판 또는 시나리오 파일을 읽을 수 없습니다.")
        return

    articles = {article["id"]: article for article in briefing.get("articles", [])[:5]}
    with st.sidebar:
        st.header("뉴스 브리핑")
        collected = briefing.get("collected_at")
        if collected:
            st.caption(f"RSS 수집 · {collected[:16].replace('T', ' ')} KST")
            if datetime.now(KST) - datetime.fromisoformat(collected) > timedelta(hours=24):
                st.caption("저장된 편집판입니다. 수집 명령을 실행해 최신 기사로 갱신할 수 있습니다.")
        st.caption("한국경제 RSS · 최신 발행순 · 최대 5건")
        st.button("저장된 편집판 다시 읽기")
        if articles:
            issue_id = st.radio(
                "읽을 기사", list(articles),
                format_func=lambda key: articles[key]["title"],
            )
    if not articles:
        st.info("표시할 기사가 없습니다. 프로젝트 폴더에서 `python collect_news.py`를 실행해 주세요.")
        return

    article = articles[issue_id]
    st.caption(f'{article["category"]} · {article["source"]} · {article["published_at"]}')
    st.subheader(article["title"])
    st.caption("언론 보도 · 독립 검증 전")
    if is_web_url(article["url"]):
        st.link_button("기사 원문", article["url"])
    if article.get("description"):
        with st.expander("RSS에 실린 기사 소개"):
            st.text(article["description"])
    scenario = scenarios.get(article.get("template")) or scenarios.get(article.get("fallback_template"))
    if not scenario:
        st.info("연결된 학습 시나리오가 없습니다.")
        return

    choices = scenario["choices"]
    labels = [f"{letter}. {choice['action']}" for letter, choice in zip("AB", choices)]
    closes_at = briefing.get("voting_closes_at")
    closes_at = datetime.fromisoformat(closes_at) if closes_at else None
    voter = st.session_state.setdefault("voter", uuid4().hex)
    impact, discussion, results, finance = st.tabs(
        ["시나리오 비교", "근거·투표", "투표 결과·후속 전개", "업종·재무"]
    )
    with impact:
        with st.container(border=True):
            st.caption("가상 학습 시나리오" if article.get("template") else "같은 분야의 가상 학습 시나리오")
            st.markdown(f"### {scenario['title']}")
            st.write(scenario["story"])
        selected = st.radio("당신이라면 어떤 행동을 선택하겠어요?", range(len(labels)),
                            format_func=labels.__getitem__, key=f"choice-{issue_id}")
        st.markdown("#### 선택의 파급효과")
        show_path(choices[selected])
        with st.expander(f"다른 선택과 비교 · {labels[1 - selected]}"):
            show_path(choices[1 - selected])
        st.markdown(f"**성립 조건** · {scenario['conditions']}")
        st.markdown(f"**이후 확인할 지표** · {scenario['indicators']}")
        st.caption("파급효과의 방향과 크기는 조건에 따라 달라질 수 있습니다.")
    with discussion:
        show_discussion(issue_id, voter, labels, selected, closes_at)
    with results:
        show_results(issue_id, voter, labels, scenario, closes_at)
    with finance:
        show_finance(scenario, issue_id)


if __name__ == "__main__":
    main()
