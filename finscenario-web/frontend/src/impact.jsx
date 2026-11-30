import { useState } from 'react';
import { scenarioLabel } from './debate.jsx';
import { buildImpact } from './impact-data.js';
import './impact.css';

const icons = {
  bank: 'M3 9h18L12 3 3 9ZM5 20h14M7 10v7m5-7v7m5-7v7M3 21h18',
  chart: 'M4 4v16h16M7 15l4-4 3 2 5-6m-4 0h4v4',
  people: 'M15 21v-3a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v3m18 0v-3a4 4 0 0 0-3-4M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm7-8a4 4 0 0 1 0 8',
  factory: 'M3 21V10l6 4V9l6 4V4h4l2 17H3Zm4-4h1m4 0h1m4 0h1',
  chip: 'M7 7h10v10H7zM9 3v4m6-4v4m-6 10v4m6-4v4M3 9h4m-4 6h4m10-6h4m-4 6h4m-10-4h2v2h-2z',
  box: 'M3 7l9-4 9 4v10l-9 4-9-4V7Zm0 0 9 4 9-4m-9 4v10M7 5l9 4',
  bolt: 'M13 2 4 14h7l-1 8 10-12h-7l1-8Z',
  home: 'M3 11l9-8 9 8m-2-2v12H5V9m5 12v-7h4v7',
  branch: 'M6 3v13a3 3 0 1 0 3 3H6m0-7h6a6 6 0 0 0 6-6m-3 1 3-3 3 3',
};

function Icon({ name }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"
    strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>;
}

function NodeButton({ node, selected, onSelect }) {
  return <button type="button" className={`impact-node ${node.tone}`} aria-pressed={selected === node.id}
    aria-controls="impact-detail" onClick={() => onSelect(node.id)}>
    <span className="impact-icon"><Icon name={node.icon} /></span>
    <span>{node.label}</span><span className="impact-chevron" aria-hidden="true">›</span>
  </button>;
}

function Arrows({ previous, next }) {
  const position = (index, count) => (index + .5) * 200 / count;
  return <svg className="impact-arrows" aria-hidden="true" viewBox="0 0 200 28" preserveAspectRatio="none">
    {next.map((node, index) => {
      const end = position(index, next.length);
      return <g key={node.id}>
        {previous.map((parent, parentIndex) => {
          const start = position(parentIndex, previous.length);
          return (!node.from || node.from === parent.id) &&
            <path key={parent.id} d={`M ${start} 0 C ${start} 14 ${end} 7 ${end} 24`} />;
        })}
        <path d={`M ${end - 2} 20 L ${end} 25 L ${end + 2} 20`} />
      </g>;
    })}
  </svg>;
}

function ImpactGraph({ model, selected, onSelect }) {
  return <section className="card impact-graph">
    <h2>경제적 파급효과</h2>
    <p className="impact-intro">노드를 선택해 영향이 전달되는 이유와 확인할 지표를 살펴보세요.</p>
    <ul className="impact-legend"><li className="expected">기대효과</li><li className="risk">위험요인</li>
      <li className="uncertain">조건부 경로</li></ul>
    <ol className="impact-flow">{model.layers.map((layer, index) =>
      <li key={layer[0].id}>
        {index > 0 && <Arrows previous={model.layers[index - 1]} next={layer} />}
        <p className="impact-stage">{index === 0 ? '출발점' : index === model.layers.length - 1 ? '후속 파급효과' : `${index}차 파급효과`}</p>
        <div className="impact-layer" data-columns={layer.length}>
          {layer.map(node => <div key={node.id}>
            {index > 0 && <p className="impact-edge">{node.reason}</p>}
            <NodeButton node={node} selected={selected} onSelect={onSelect} />
          </div>)}
        </div>
        {index === model.branchIndex && <div className="impact-branches">
          <div className="impact-fork" aria-hidden="true" />
          {model.branches.map((node, branchIndex) => <div key={node.id}>
            <p className="impact-edge"><span aria-hidden="true">↳ </span>{branchIndex === 0 ? '전달력이 약해지면' : '다른 변수가 작용하면'}</p>
            <NodeButton node={node} selected={selected} onSelect={onSelect} />
          </div>)}
        </div>}
      </li>)}</ol>
  </section>;
}

function Observations({ series }) {
  const points = (series?.points ?? []).filter(point => point.date && Number.isFinite(point.value))
    .slice().sort((a, b) => a.date.localeCompare(b.date));
  if (points.length < 2) return <dl className="impact-facts">
    <div><dt>실제 지표 변화 · 관측 시점</dt><dd>실측 자료 미연동</dd></div>
    <div><dt>예상과 실제 비교</dt><dd>검증 대기</dd></div>
  </dl>;

  const first = points[0];
  const last = points.at(-1);
  const minimum = Math.min(...points.map(point => point.value));
  const span = Math.max(...points.map(point => point.value)) - minimum || 1;
  const coordinates = points.map(({ value }, index) => [10 + index * 280 / (points.length - 1), 76 - (value - minimum) * 64 / span]);
  const actual = Math.sign(last.value - first.value);
  const direction = actual > 0 ? '↑ 증가' : actual < 0 ? '↓ 감소' : '→ 유지';
  const comparable = [-1, 0, 1].includes(series.expectedDirection);
  return <div>
    <svg className="impact-series" viewBox="0 0 300 88" role="img" aria-label={`${first.date}부터 ${last.date}까지 ${direction}`}>
      <path d="M10 12v64h280" fill="none" stroke="#bed4d0" />
      <polyline points={coordinates.map(point => point.join(',')).join(' ')} fill="none" stroke="#087769" strokeWidth="2.5" />
      {coordinates.map(([x, y], index) => <circle key={index} cx={x} cy={y} r="3" fill="#087769">
        <title>{`${points[index].date} · ${points[index].value} ${series.unit ?? ''}`}</title>
      </circle>)}
    </svg>
    <dl className="impact-facts">
      <div><dt>실제 지표 변화 · 관측 시점</dt><dd>{direction} · {first.value} → {last.value} {series.unit}<br />{first.date} ~ {last.date}</dd></div>
      <div><dt>예상과 실제 비교</dt><dd>{comparable ? actual === series.expectedDirection ? '방향 일치' : '방향 차이' : '조건부 전망 · 방향 비교 보류'}</dd></div>
      <div><dt>검증 상태</dt><dd>실측 자료 확인 · 인과관계 평가 보류</dd></div>
      {series.source && <div><dt>관측 자료 출처</dt><dd>{series.source}</dd></div>}
    </dl>
  </div>;
}

function NodeDetails({ node, issue, model }) {
  const [source, url, description] = issue.source;
  return <aside className="card impact-detail" id="impact-detail" aria-labelledby="impact-detail-title">
    <div className="impact-detail-head">
      <span className="impact-icon"><Icon name={node.icon} /></span>
      <h2 id="impact-detail-title" tabIndex={-1} aria-live="polite">{node.label}</h2>
    </div>
    <dl className="impact-facts">
      <div><dt>어떤 변화가 생길 수 있나요?</dt><dd>{node.effect}</dd></div>
      <div><dt>왜 영향이 이어지나요?</dt><dd>{node.reason}</dd></div>
      <div><dt>시나리오가 성립하는 조건</dt><dd>{model.assumption}</dd></div>
    </dl>
    <section className="impact-verification">
      <h3>이 파급효과 검증하기</h3>
      <dl className="impact-facts">
        <div><dt>확인할 지표</dt><dd>{node.indicator}</dd></div>
        <div><dt>시나리오 예상 방향</dt><dd>{node.direction}</dd></div>
      </dl>
      <Observations series={node.observations} />
      <p className="impact-note">예상과 실제의 방향이 달라도 시차와 다른 변수를 함께 살펴보세요. {model.branches[1].effect} 방향이 같아도 인과관계는 별도로 확인해야 합니다.</p>
      <div className="impact-sources"><a href={url} title={description} target="_blank" rel="noreferrer">{source} ↗</a>
        {issue.id !== 'rates' && <a href="https://ecos.bok.or.kr/" target="_blank" rel="noreferrer">ECOS 경제통계 ↗</a>}
        {issue.id !== 'chips' && <a href="https://dart.fss.or.kr/" target="_blank" rel="noreferrer">DART 기업공시 ↗</a>}
      </div>
    </section>
  </aside>;
}

export function Impact({ issue, activity, busy, mutate, issueLink }) {
  const counts = activity.counts[issue.id] ?? [0, 0, 0];
  const winner = counts.indexOf(Math.max(...counts));
  const closed = activity.closed.includes(issue.id);
  const total = counts.reduce((sum, count) => sum + count, 0);
  const model = buildImpact(issue, winner);
  const nodes = [...model.layers.flat(), ...model.branches];
  const [selection, setSelection] = useState(model.layers[0][0].id);
  const active = nodes.find(node => node.id === selection) ?? nodes[0];
  const selected = { ...active, observations: issue.impactObservations?.[winner]?.[active.id] };
  function selectNode(id) {
    setSelection(id);
    if (matchMedia('(max-width: 760px)').matches) {
      document.getElementById('impact-detail-title')?.focus();
    }
  }
  return <div className="impact-page">
    <section className="card impact-summary">
      <div><p className="meta">{closed ? '투표 선정 시나리오' : issue.news_article_id ? '학습용 시나리오 분석' : '진행 중 · 시연 분석 미리보기'}</p>
        <h2>{scenarioLabel(issue, winner)}</h2><p>{model.goal}</p>
        <div className="actions"><a className="button secondary" href={issueLink(issue.id, 'compare')}>전체 시나리오 비교</a>
          {closed && <button className="quiet" type="button" disabled={busy} onClick={async () => {
            const current = location.hash;
            if (await mutate(`/issues/${issue.id}/closed`, { active: false }) && location.hash === current) location.hash = issueLink(issue.id, 'debate');
          }}>{issue.news_article_id ? '내 투표 다시 열기' : '시연 투표 다시 열기'}</button>}</div>
      </div>
      <div><h3>투표 결과 <small>총 {total}표</small></h3>
        <ul className="impact-votes">{counts.map((count, index) => <li key={index}>
          <span>{scenarioLabel(issue, index)}</span><strong>{count}표</strong>
          <span className={`impact-vote-track ${index === winner ? 'winner' : ''}`} aria-hidden="true">
            <span style={{ width: `${total ? count / total * 100 : 0}%` }} /></span>
        </li>)}</ul>
      </div>
    </section>
    <div className="impact-workspace">
      <ImpactGraph model={model} selected={selected.id} onSelect={selectNode} />
      <NodeDetails node={selected} issue={issue} model={model} />
    </div>
    <section className="card"><h2>시점별로 확인할 영향</h2>
      <ol className="impact-timeline">{issue.impact.map(([period, effect]) => <li key={period}>
        <h3>{period}</h3><p>{effect}</p>
      </li>)}</ol>
      <p className="impact-note"><strong>함께 추적할 지표</strong> {issue.indicator}</p>
      <p className="impact-note">전제가 충족됐나요? 직접 영향과 후속 영향은 예상한 방향으로 움직였나요?</p>
    </section>
    <section className="card"><h2>산업·자산과 기업 재무</h2>
      <p className="impact-intro">검토 대상 · {issue.asset}</p>
      <div className="impact-finance">{model.finance.map(([icon, name, effect, metric]) => <article key={name}>
        <span className="impact-icon"><Icon name={icon} /></span><h3>{name}</h3><p>{effect}</p>
        <dl className="impact-facts"><div><dt>확인할 지표</dt><dd>{metric}</dd></div></dl>
      </article>)}</div>
      <p className="impact-note"><strong>기업에서 확인할 지표</strong> {issue.company}</p>
      <p className="impact-note">기업별 평가는 비교 가능한 공시와 연결 재무제표를 확보한 뒤 진행합니다.</p>
      <a href="https://dart.fss.or.kr/" target="_blank" rel="noreferrer">DART 공시 자료 확인 ↗</a>
    </section>
  </div>;
}
