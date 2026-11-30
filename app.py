from urllib.parse import urlsplit
from uuid import uuid4

import streamlit as st

from issues import EDITION, EXAMPLES, IMPACT_GUIDE


ISSUES = EDITION["issues"]
STAGES = ("이슈 이해", "시나리오 비교", "토론·투표", "파급효과·검증")
EVIDENCE_TYPES = ("공식 통계", "언론 보도", "전문가 의견", "경제적 인과관계", "논리적 추론", "개인 경험")
SEED_VOTES = (14, 21, 9)
NEW_PROPOSAL = "새로운 대안 제안"


def navigate(page, issue_id=None, stage=STAGES[0], choice=None):
    st.session_state.update(page=page, issue_id=issue_id, stage=stage, reply=None, choice=choice)


def toggle(items, value):
    if value in items:
        items.remove(value)
    else:
        items.add(value)


def save_button(issue, context):
    issue_id = issue["id"]
    saved = st.session_state.saved
    st.button("저장 해제" if issue_id in saved else "이슈 저장",
              key=f"save-{context}-{issue_id}", on_click=toggle, args=(saved, issue_id))


def issue_list(issues, context, stage=STAGES[0]):
    for issue in issues:
        with st.container(border=True):
            st.caption(f'{issue["category"]} · {issue["minutes"]}분 학습')
            st.subheader(issue["title"])
            st.write(issue["summary"])
            open_column, save_column = st.columns(2)
            with open_column:
                st.button("토론·투표 보기" if stage == STAGES[2] else "이슈 읽기",
                          key=f'open-{context}-{issue["id"]}', on_click=navigate,
                          args=("issue", issue["id"], stage))
            with save_column:
                save_button(issue, context)


def pairs(entries):
    for label, description in entries:
        st.markdown(f"**{label}**")
        st.write(description)


def source_link(issue):
    name, url, description = issue["source"]
    st.link_button(name, url)
    st.caption(description)


def brief(issue):
    st.subheader("어떤 결정을 내려야 할까요?")
    st.write(issue["challenge"])
    st.subheader("상황의 흐름")
    pairs(issue["timeline"])
    st.subheader("누가 영향을 받나요?")
    pairs(issue["actors"])
    st.subheader("핵심 경제 개념")
    pairs([(issue["concept"], issue["definition"])])
    st.subheader("배경 사실과 출처")
    for fact in issue["facts"]:
        st.write("•", fact)
    source_link(issue)
    st.button("시나리오 비교 시작", on_click=navigate, args=("issue", issue["id"], STAGES[1]))


def scenario_labels(issue):
    return [f"{letter} · {scenario[0]}" for letter, scenario in zip("ABC", issue["scenarios"])]


def scenario_details(scenario):
    _, goal, assumption, chain, risk, counter = scenario
    st.write(goal)
    pairs([
        ("성립 전제", assumption),
        ("가능한 전개", " → ".join(chain.split("|"))),
        ("실패 조건", risk),
        ("검토할 변수", counter),
    ])


def scenarios(issue):
    st.session_state.read.add(issue["id"])
    st.subheader("어떤 선택을 하시겠습니까?")
    for index, column in enumerate(st.columns(3)):
        with column, st.container(border=True):
            st.markdown(f"**{scenario_labels(issue)[index]}**")
            scenario_details(issue["scenarios"][index])
            st.button("이 관점에서 토론하기", key=f"choose-{index}", on_click=navigate,
                      args=("issue", issue["id"], STAGES[2], index))


def example_post(issue_id):
    scenario, claim, evidence, change = EXAMPLES[issue_id]
    return dict(id=f"sample-{issue_id}", scenario=scenario, claim=claim, evidence=evidence,
                change=change, type="경제적 인과관계", example=True)


def show_post(post, labels, posts, depth=0):
    state = st.session_state
    post_id = post["id"]
    scenario = post["scenario"]
    with st.container(border=True):
        st.caption(f'{labels[scenario] if scenario != "new" else NEW_PROPOSAL} · '
                   f'{"시연 의견" if post.get("example") else "작성 의견"}')
        st.text(post["claim"])
        for key, label in (("evidence", f'근거 · {post["type"]}'), ("risk", "예상 위험 및 반론"),
                           ("condition", "성립 조건"), ("change", "의견 변경 조건")):
            if post.get(key):
                st.markdown(f"**{label}**")
                st.text(post[key])
        if post.get("source"):
            st.link_button("근거 자료 열기", post["source"])
        helpful = int(post_id in state.helpful)
        st.button(f"유용한 근거 {helpful}", key=f"helpful-{post_id}",
                  on_click=toggle, args=(state.helpful, post_id))
        st.button("반론 작성", key=f"reply-{post_id}", on_click=set_reply, args=(post_id,))
    for reply in reversed(posts):
        if reply["parent"] == post_id:
            st.caption(f"↳ 반론 · 답글 깊이 {depth + 1}")
            show_post(reply, labels, posts, depth + 1)


def set_reply(post_id):
    st.session_state.reply = post_id


def valid_source(source):
    try:
        url = urlsplit(source)
        return url.scheme in ("http", "https") and bool(url.hostname) and not any(
            character.isspace() for character in source
        )
    except ValueError:
        return False


def post_form(issue_id, labels, posts, sample):
    state = st.session_state
    if state.reply:
        parent = next((post for post in [sample, *posts] if post["id"] == state.reply), None)
        if parent:
            st.caption("반론 대상")
            st.text(parent["claim"])
        st.button("반론 취소", on_click=set_reply, args=(None,))
    form_key = f"post-{issue_id}-{state.form_revision}"
    with st.form(form_key):
        scenario = st.selectbox("지지 시나리오 또는 새 대안", [*range(len(labels)), "new"],
                                index=state.choice, key=f"{form_key}-scenario",
                                format_func=lambda item: NEW_PROPOSAL if item == "new" else labels[item])
        claim = st.text_input("핵심 주장", max_chars=140, key=f"{form_key}-claim")
        evidence = st.text_area("근거", max_chars=1500, key=f"{form_key}-evidence")
        evidence_type = st.selectbox("근거 유형", EVIDENCE_TYPES, key=f"{form_key}-evidence_type")
        source = st.text_input("자료 출처 URL", max_chars=500, key=f"{form_key}-source")
        external = st.checkbox("외부 기사나 자료를 인용했어요", key=f"{form_key}-external")
        risk = st.text_area("예상 위험 및 반론", max_chars=1500, key=f"{form_key}-risk")
        condition = st.text_area("성립 조건", max_chars=1500, key=f"{form_key}-condition")
        change = st.text_area("의견 변경 조건", max_chars=1500, key=f"{form_key}-change")
        submitted = st.form_submit_button("토론 의견 등록")
    if not submitted:
        return
    if scenario is None or not claim.strip() or not evidence.strip():
        st.error("시나리오를 선택하고 주장과 근거를 입력해 주세요.")
    elif (external or source.strip()) and not valid_source(source.strip()):
        st.error("자료 출처에 올바른 HTTP 또는 HTTPS 주소를 입력해 주세요.")
    else:
        state.posts.insert(0, dict(
            id=uuid4().hex, issue=issue_id, scenario=scenario, type=evidence_type,
            claim=claim.strip(), evidence=evidence.strip(), source=source.strip(),
            risk=risk.strip(), condition=condition.strip(), change=change.strip(), parent=state.reply,
        ))
        state.form_success = True
        state.reply = None
        state.choice = None
        state.form_revision += 1
        st.rerun()


def vote_counts(issue_id):
    vote = st.session_state.votes.get(issue_id)
    return [count + (vote == index) for index, count in enumerate(SEED_VOTES)]


def set_vote_status(issue_id, closed):
    if closed:
        st.session_state.closed.add(issue_id)
    else:
        st.session_state.closed.discard(issue_id)
    navigate("issue", issue_id, STAGES[3] if closed else STAGES[2])


def debate(issue):
    state = st.session_state
    issue_id = issue["id"]
    labels = scenario_labels(issue)
    posts = [post for post in state.posts if post["issue"] == issue_id]
    sample = example_post(issue_id)
    closed = issue_id in state.closed
    discussion, ballot = st.columns([3, 2])
    with discussion:
        st.subheader("근거로 토론하기")
        if state.pop("form_success", False):
            st.success("토론 의견을 등록했습니다.")
        post_form(issue_id, labels, posts, sample)
        for post in [*posts, sample]:
            if not post.get("parent"):
                show_post(post, labels, posts)
    with ballot:
        st.subheader("시나리오 투표")
        if closed:
            st.info("시연 투표를 마감했습니다.")
            st.button("선정 시나리오 분석 보기", on_click=navigate,
                      args=("issue", issue_id, STAGES[3]))
        else:
            vote = state.votes.get(issue_id)
            with st.form(f"vote-{issue_id}"):
                selected = st.radio("지지하는 시나리오", range(len(labels)), index=vote,
                                    format_func=labels.__getitem__)
                if st.form_submit_button("투표하기" if vote is None else "투표 변경"):
                    if selected is None:
                        st.warning("시나리오를 선택해 주세요.")
                    else:
                        state.votes[issue_id] = selected
                        st.success("투표를 반영했습니다.")
        counts = vote_counts(issue_id)
        total = sum(counts)
        st.markdown("**최종 집계**" if closed else "**현재 집계**")
        st.caption(f"시연 집계 · 참여 {total}명")
        for label, count in zip(labels, counts):
            st.write(f"{label} · {count / total:.0%} · {count}표")
            st.progress(count / total)
        if not closed:
            st.button("시연 투표 마감 및 결과 보기", on_click=set_vote_status, args=(issue_id, True))


def impact(issue):
    issue_id = issue["id"]
    closed = issue_id in st.session_state.closed
    counts = vote_counts(issue_id)
    winner = counts.index(max(counts))
    st.caption(f'{"투표 선정 시나리오" if closed else "시연 분석 미리보기"} · {counts[winner]}표')
    st.subheader(scenario_labels(issue)[winner])
    scenario_details(issue["scenarios"][winner])
    st.subheader("시점별로 확인할 영향")
    pairs(IMPACT_GUIDE[issue_id])
    st.subheader("산업·자산과 기업 재무")
    pairs([("검토 대상", issue["asset"]), ("기업에서 확인할 지표", issue["company"]),
           ("기업별 재무 평가", "비교 가능한 기업 공시와 연결 재무제표를 확보한 뒤 평가합니다.")])
    st.link_button("DART 공시 자료 확인", "https://dart.fss.or.kr/")
    st.subheader("사후 검증")
    pairs([("추적할 지표", issue["indicator"]),
           ("검증할 질문", "전제가 충족됐나요? 직접 영향과 후속 영향은 예상한 방향으로 움직였나요?"),
           ("검증 상태", "실측 자료 미연결 · 평가 보류")])
    source_link(issue)
    st.button("전체 시나리오 비교", on_click=navigate, args=("issue", issue_id, STAGES[1]))
    if closed:
        st.button("시연 투표 다시 열기", on_click=set_vote_status, args=(issue_id, False))


def main():
    st.set_page_config(page_title="FINSCENARIO", layout="wide")
    state = st.session_state
    if "page" not in state:
        navigate("home")
        state.update(saved=set(), read=set(), votes={}, posts=[], helpful=set(), closed=set(),
                     form_revision=0)
    with st.sidebar:
        st.title("FINSCENARIO")
        for page, label in (("home", "홈"), ("issues", "이슈 탐색"), ("debates", "토론·투표"), ("me", "내 학습")):
            st.button(label, key=f"nav-{page}", on_click=navigate, args=(page,))
        query = st.text_input("이슈 검색").strip().casefold()
        if query:
            matches = [issue for issue in ISSUES if query in " ".join(
                issue[field] for field in ("title", "category", "summary", "indicator", "concept")
            ).casefold()]
            for issue in matches:
                st.button(issue["title"], key=f'search-{issue["id"]}', on_click=navigate,
                          args=("issue", issue["id"]))
            if not matches:
                st.caption("일치하는 이슈가 없습니다.")

    if state.page == "home":
        featured = ISSUES[0]
        st.title("오늘의 경제 이슈")
        st.caption(f'{EDITION["date"]} · {EDITION["label"]}')
        with st.container(border=True):
            st.caption("대표 이슈 · 가상 학습 사례")
            st.header(featured["title"])
            st.write(featured["challenge"])
            for stage, column in zip(STAGES, st.columns(len(STAGES))):
                column.button(stage, key=f"guide-{stage}", on_click=navigate,
                              args=("issue", featured["id"], stage))
        st.header("관심 이슈 TOP 5")
        st.caption("프로젝트 시연용 편성 순서입니다.")
        issue_list(ISSUES, "home")
    elif state.page == "issues":
        st.title("경제 이슈 둘러보기")
        category = st.selectbox("분야", ["전체", *dict.fromkeys(issue["category"] for issue in ISSUES)])
        issue_list([issue for issue in ISSUES if category in ("전체", issue["category"])], "library")
    elif state.page == "debates":
        st.title("토론·투표")
        issue_list(ISSUES, "debates", STAGES[2])
    elif state.page == "me":
        st.title("내 학습")
        st.caption("학습 기록은 현재 Streamlit 세션에 저장됩니다.")
        stats = [("학습 이슈", state.read), ("저장한 이슈", state.saved),
                 ("투표 참여", state.votes), ("작성한 의견", state.posts)]
        for column, (label, records) in zip(st.columns(4), stats):
            column.metric(label, len(records))
        st.header("저장한 이슈")
        saved = [issue for issue in ISSUES if issue["id"] in state.saved]
        if saved:
            issue_list(saved, "saved")
        else:
            st.write("저장한 이슈가 없습니다.")
        st.header("최근 학습 활동")
        participated = state.read | state.votes.keys() | {post["issue"] for post in state.posts}
        history = [issue for issue in ISSUES if issue["id"] in participated]
        if history:
            issue_list(history, "history")
        else:
            st.write("학습 활동이 없습니다.")
    else:
        issue = next(issue for issue in ISSUES if issue["id"] == state.issue_id)
        st.caption(f'{issue["category"]} · {issue["minutes"]}분 학습 · 가상 학습 사례')
        st.title(issue["title"])
        st.write(issue["summary"])
        save_button(issue, "detail")
        for stage, column in zip(STAGES, st.columns(len(STAGES))):
            column.button(stage, key=f"stage-{stage}", type="primary" if state.stage == stage else "secondary",
                          on_click=navigate, args=("issue", issue["id"], stage))
        render = dict(zip(STAGES, (brief, scenarios, debate, impact)))
        render[state.stage](issue)


if __name__ == "__main__":
    main()
