import { useRef, useState } from 'react';

const evidenceTypes = ['공식 통계', '언론 보도', '전문가 의견', '경제적 인과관계', '논리적 추론', '개인 경험'];
const newProposal = '새로운 대안 제안';
const optionalFields = [['risk', '예상 위험 및 반론'], ['condition', '성립 조건'], ['change', '의견 변경 조건']];

export function scenarioLabel(issue, index) {
  return `${'ABC'[index]} · ${issue.scenarios[index][0]}`;
}

function OpinionForm({ issue, choice, parent, clearParent, busy, mutate, formRef }) {
  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const scenario = values.get('scenario');
    const payload = { ...Object.fromEntries(values), scenario: scenario === 'new' ? scenario : Number(scenario),
      external: values.has('external'), parent: parent?.id ?? null };
    if (await mutate(`/issues/${issue.id}/posts`, payload, { method: 'POST', message: '토론 의견을 등록했습니다.' })) {
      form.reset();
      clearParent();
    }
  }

  return <form className="opinion-form" onSubmit={submit} ref={formRef}>
    {parent && <div className="reply-context"><p><strong>반론 대상</strong> {parent.claim}</p>
      <button type="button" className="quiet" onClick={clearParent}>반론 취소</button></div>}
    <label>지지 시나리오 또는 새 대안<select name="scenario" defaultValue={choice} required>
      <option value="" disabled>선택해 주세요</option>
      {issue.scenarios.map((scenario, index) => <option value={index} key={scenario[0]}>{scenarioLabel(issue, index)}</option>)}
      <option value="new">{newProposal}</option>
    </select></label>
    <label>핵심 주장<input name="claim" maxLength={140} required /></label>
    <label>근거<textarea name="evidence" maxLength={1500} rows={4} required /></label>
    <div className="form-row"><label>근거 유형<select name="type">{evidenceTypes.map(type => <option key={type}>{type}</option>)}</select></label>
      <label>자료 출처 URL<input name="source" type="url" maxLength={500} placeholder="https://" /></label></div>
    <label className="inline"><input name="external" type="checkbox" />외부 기사나 자료를 인용했어요</label>
    {optionalFields.map(([name, label]) => <label key={name}>{label}<textarea name={name} maxLength={1500} rows={2} /></label>)}
    <button type="submit" className="primary" disabled={busy}>토론 의견 등록</button>
  </form>;
}

function Post({ post, issue, childrenById, activity, busy, mutate, reply }) {
  const helpful = activity.helpful.includes(post.id);
  const label = post.scenario === 'new' ? newProposal : scenarioLabel(issue, post.scenario);
  const details = [['evidence', `근거 · ${post.type}`], ...optionalFields];
  return <div className="thread"><article className="post">
    <p className="meta">{label} · {post.example ? '시연 의견' : post.parent ? '반론' : '작성 의견'}</p>
    <h3>{post.claim}</h3>
    <dl className="details">{details.filter(([name]) => post[name]).map(([name, title]) =>
      <div key={name}><dt>{title}</dt><dd>{post[name]}</dd></div>)}</dl>
    {post.source && <a href={post.source} target="_blank" rel="noreferrer">근거 자료 열기</a>}
    <div className="actions"><button className="quiet" type="button" aria-pressed={helpful} disabled={busy}
      onClick={() => mutate(`/issues/${issue.id}/posts/${post.id}/helpful`, { active: !helpful })}>유용한 근거 {Number(helpful)}</button>
      <button className="quiet" type="button" onClick={() => reply(post)}>반론 작성</button></div>
  </article>
    {childrenById.get(post.id)?.map(child => <Post key={child.id} post={child} issue={issue}
      childrenById={childrenById} activity={activity} busy={busy} mutate={mutate} reply={reply} />)}
  </div>;
}

function Vote({ issue, activity, busy, mutate, impactLink }) {
  const vote = activity.votes[issue.id];
  const closed = activity.closed.includes(issue.id);
  const counts = activity.counts[issue.id] ?? [0, 0, 0];
  const total = counts.reduce((sum, count) => sum + count, 0);
  const news = Boolean(issue.news_article_id);

  function submit(event) {
    event.preventDefault();
    const scenario = Number(new FormData(event.currentTarget).get('vote'));
    void mutate(`/issues/${issue.id}/vote`, { scenario }, { message: '투표를 반영했습니다.' });
  }

  return <section className="card ballot"><h2>시나리오 투표</h2>
    {closed ? <><p>{news ? '내 투표 결과를 확정했습니다.' : '시연 투표를 마감했습니다.'}</p><a className="button secondary" href={impactLink}>선정 시나리오 분석 보기</a></> :
      <form onSubmit={submit}><fieldset key={vote ?? 'none'}><legend>지지하는 시나리오</legend>
        {issue.scenarios.map((scenario, index) => <label className="vote-choice" key={scenario[0]}>
          <input type="radio" name="vote" value={index} defaultChecked={index === vote} required />{scenarioLabel(issue, index)}
        </label>)}
      </fieldset><button className="primary" disabled={busy}>{vote === undefined ? '투표하기' : '투표 변경'}</button></form>}
    <h3>{closed ? '최종 집계' : '현재 집계'}</h3><p className="meta">{news ? '내 브라우저 기록' : `시연 집계 · 참여 ${total}명`}</p>
    <ul className="results">{counts.map((count, index) => <li key={index}>
      <div><span>{scenarioLabel(issue, index)}</span><strong>{total ? Math.round(count / total * 100) : 0}% · {count}표</strong></div>
      <progress max={total || 1} value={count} aria-label={scenarioLabel(issue, index)} />
    </li>)}</ul>
    {!closed && <button className="secondary" type="button" disabled={busy || (news && !total)} onClick={async () => {
      const current = location.hash;
      if (await mutate(`/issues/${issue.id}/closed`, { active: true }) && location.hash === current) location.hash = impactLink;
    }}>{news ? '내 투표 확정 및 결과 보기' : '시연 투표 마감 및 결과 보기'}</button>}
  </section>;
}

export function Debate({ issue, choice, activity, busy, mutate, impactLink }) {
  const [parent, setParent] = useState(null);
  const form = useRef(null);
  const posts = activity.posts[issue.id] ?? [];
  const threads = posts.filter(post => !post.parent);
  if (issue.sample) threads.push(issue.sample);
  const childrenById = new Map();
  for (const post of posts) {
    if (!post.parent) continue;
    const siblings = childrenById.get(post.parent) ?? [];
    siblings.unshift(post);
    childrenById.set(post.parent, siblings);
  }

  function reply(post) {
    setParent(post);
    form.current.elements.claim.focus({ preventScroll: true });
    form.current.scrollIntoView({ block: 'start' });
  }

  return <div className="content-grid debate-grid">
    <section className="card"><h2>근거로 토론하기</h2>
      {issue.debate_question && <p>{issue.debate_question}</p>}
      <OpinionForm issue={issue} choice={choice} parent={parent} clearParent={() => setParent(null)} busy={busy} mutate={mutate} formRef={form} />
      <h2 className="thread-title">토론 의견</h2>
      {!threads.length && <p className="empty">아직 작성한 토론 의견이 없습니다.</p>}
      {threads.map(post => <Post key={post.id} post={post} issue={issue}
        childrenById={childrenById} activity={activity} busy={busy} mutate={mutate} reply={reply} />)}
    </section>
    <Vote issue={issue} activity={activity} busy={busy} mutate={mutate} impactLink={impactLink} />
  </div>;
}
