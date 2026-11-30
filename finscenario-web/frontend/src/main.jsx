import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Debate, scenarioLabel } from './debate.jsx';
import { Impact } from './impact.jsx';
import './style.css';

const pages = { home: '홈', issues: '이슈 탐색', debates: '토론·투표', me: '내 학습' };
const stages = { brief: '이슈 이해', compare: '시나리오 비교', debate: '토론·투표', impact: '파급효과·검증' };
const images = { rates: 'seoul', chips: 'chips', trade: 'trade', housing: 'homes', power: 'power' };
const issueLink = (id, stage = 'brief', choice) => `#/issue/${id}/${stage}${choice === undefined ? '' : `/${choice}`}`;

async function request(path, method = 'GET', body, signal) {
  const options = { method, signal, cache: 'no-store' };
  if (body !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(`/api${path}`, options);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const detail = data?.detail;
    const validation = Array.isArray(detail) && detail.find(item => item.type === 'value_error');
    throw new Error(typeof detail === 'string' ? detail : validation?.msg.replace(/^Value error, /, '') ||
      (response.status === 422 ? '필수 항목과 입력 내용을 확인해 주세요.' : '서버 응답을 받을 수 없습니다. 잠시 후 다시 시도해 주세요.'));
  }
  return data;
}

function readRoute() {
  const [page = 'home', id, stage = 'brief', rawChoice] = location.hash.slice(2).split('/').filter(Boolean);
  return { page, id, stage: Object.hasOwn(stages, stage) ? stage : 'brief',
    choice: /^[0-2]$/.test(rawChoice) ? rawChoice : '' };
}

function Save({ issue, activity, busy, mutate }) {
  const saved = activity.saved.includes(issue.id);
  return <button className="quiet" type="button" aria-pressed={saved} disabled={busy}
    onClick={() => mutate(`/issues/${issue.id}/saved`, { active: !saved })}>{saved ? '저장 해제' : '이슈 저장'}</button>;
}

function IssueList({ issues, stage = 'brief', ...actions }) {
  if (!issues.length) return <p className="empty">표시할 이슈가 없습니다.</p>;
  return <div className="grid">{issues.map(issue => <article className="card issue-card" key={issue.id}>
    {images[issue.id] && <img src={`/images/${images[issue.id]}.webp`} alt="" loading="lazy" />}
    <div className="card-content">
      <p className="meta">{issue.category} · {issue.minutes}분 학습</p>
      <h3><a href={issueLink(issue.id, stage)}>{issue.title}</a></h3>
      <p>{issue.summary}</p>
      <div className="actions"><a className="button secondary" href={issueLink(issue.id, stage)}>
        {stage === 'debate' ? '토론·투표 보기' : '이슈 읽기'}</a><Save issue={issue} {...actions} /></div>
    </div>
  </article>)}</div>;
}

function formatNewsDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul', dateStyle: 'medium', timeStyle: 'short',
  }).format(date);
}

function NewsFeed({ news, issues }) {
  const byArticle = new Map(issues.map(issue => [issue.news_article_id, issue]));
  return <section>
    <div className="section-heading"><h2>오늘의 뉴스 화두</h2></div>
    {news.articles.length ? <>
      <p className="meta">GNews · {news.news_date && `${news.news_date} 발행 기사 · `}마지막 수집 {formatNewsDate(news.collected_at)}</p>
      <div className="grid">{news.articles.map(article => {
        const lesson = byArticle.get(article.id);
        return <article className="card news-card" key={article.id}>
          <p className="meta">{article.category} · {article.source} · {formatNewsDate(article.published_at)}</p>
          <h3><a href={article.url} target="_blank" rel="noreferrer">{article.title}</a></h3>
          {article.description && <p>{article.description}</p>}
          {lesson && <>
            <p><strong>토론 질문</strong> {lesson.debate_question}</p>
            <div className="actions">
              <a className="button secondary" href={issueLink(lesson.id, 'compare')}>시나리오 비교</a>
              <a className="button secondary" href={issueLink(lesson.id, 'debate')}>토론·투표</a>
            </div>
          </>}
        </article>;
      })}</div>
    </> : <p className="empty">오늘의 뉴스가 아직 준비되지 않았습니다. 다음 정기 갱신 후 다시 방문해 주세요.</p>}
  </section>;
}

function Details({ entries }) {
  return <dl className="details">{entries.map(([label, value]) => <div key={label}>
    <dt>{label}</dt><dd>{value}</dd>
  </div>)}</dl>;
}

function Source({ issue }) {
  const [name, url, description] = issue.source;
  return <p className="source"><a href={url} target="_blank" rel="noreferrer">{name}</a><small>{description}</small></p>;
}

function Brief({ issue }) {
  return <div className="content-grid">
    <section className="card"><h2>어떤 결정을 내려야 할까요?</h2><p>{issue.challenge}</p>
      <h3>상황의 흐름</h3><Details entries={issue.timeline} />
      <a className="button primary" href={issueLink(issue.id, 'compare')}>시나리오 비교 시작</a>
    </section>
    <section className="card"><h2>누가 영향을 받나요?</h2><Details entries={issue.actors} />
      <h3>핵심 경제 개념</h3><Details entries={[[issue.concept, issue.definition]]} />
      <h3>배경 사실과 출처</h3><ul>{issue.facts.map(fact => <li key={fact}>{fact}</li>)}</ul><Source issue={issue} />
    </section>
  </div>;
}

function ScenarioDetails({ scenario }) {
  const [, goal, assumption, chain, risk, counter] = scenario;
  return <><p>{goal}</p><Details entries={[
    ['성립 전제', assumption], ['가능한 전개', chain.split('|').join(' → ')],
    ['실패 조건', risk], ['검토할 변수', counter],
  ]} /></>;
}

function Compare({ issue }) {
  return <section><h2>어떤 선택을 하시겠습니까?</h2>
    {issue.news_article_id && <p>기사에 기반한 학습용 가정입니다. 각 선택이 성립하는 조건과 위험을 비교해 보세요.</p>}
    <div className="grid">{issue.scenarios.map((scenario, index) =>
    <article className="card scenario" key={scenario[0]}>
      <h3>{scenarioLabel(issue, index)}</h3><ScenarioDetails scenario={scenario} />
      <a className="button secondary" href={issueLink(issue.id, 'debate', index)}>이 관점에서 토론하기</a>
    </article>)}</div></section>;
}

function IssuePage({ issue, route, ...actions }) {
  const { stage, choice } = route;
  return <>
    <section className="page-heading"><p className="meta">{issue.category} · {issue.minutes}분 학습 · {issue.news_article_id ? '뉴스 기반 학습' : '가상 학습 사례'}</p>
      <h1>{issue.title}</h1><p>{issue.summary}</p>
      {issue.news_article_id && stage !== 'brief' && <Source issue={issue} />}
      <Save issue={issue} {...actions} /></section>
    <nav className="stages" aria-label="학습 단계">{Object.entries(stages).map(([key, label]) =>
      <a href={issueLink(issue.id, key)} aria-current={stage === key ? 'page' : undefined} key={key}>{label}</a>)}</nav>
    {stage === 'brief' && <Brief issue={issue} />}
    {stage === 'compare' && <Compare issue={issue} />}
    {stage === 'debate' && <Debate key={`${issue.id}-${choice}`} issue={issue} choice={choice}
      impactLink={issueLink(issue.id, 'impact')} {...actions} />}
    {stage === 'impact' && <Impact key={issue.id} issue={issue} issueLink={issueLink} {...actions} />}
  </>;
}

function Home({ data, ...actions }) {
  const newsIssues = data.issues.filter(issue => issue.news_article_id);
  const curated = data.issues.filter(issue => !issue.news_article_id);
  const leadArticle = data.news.articles.find(article => article.category === '경제');
  const featured = newsIssues.find(issue => issue.news_article_id === leadArticle?.id) ?? newsIssues[0] ?? curated[0];
  const image = images[featured.id];
  const edition = featured.news_article_id ? [data.news.news_date, '뉴스 기반 학습'].filter(Boolean).join(' · ') :
    `${data.edition.date} · ${data.edition.label}`;
  return <><h1 className="home-title">오늘의 경제 이슈</h1>
    <section className="hero" style={{ '--hero-image': image ? `url('/images/${image}.webp')` : 'none' }}>
      <div className="hero-content"><p className="meta">{edition}</p>
        <h2>{featured.title}</h2><p>{featured.challenge}</p>
        <a className="button light" href={issueLink(featured.id)}>대표 이슈 읽기</a>
        <a className="button on-dark" href={issueLink(featured.id, 'compare')}>시나리오 비교</a>
      </div>
    </section>
    <NewsFeed news={data.news} issues={newsIssues} />
    <div className="section-heading"><h2>기존 학습 사례</h2><a href="#/issues">전체 이슈 보기</a></div>
    <IssueList issues={curated} {...actions} />
  </>;
}

function Browse({ issues, page, ...actions }) {
  const [category, setCategory] = useState('전체');
  const [query, setQuery] = useState('');
  const categories = ['전체', ...new Set(issues.map(issue => issue.category))];
  const search = query.trim().toLocaleLowerCase('ko');
  const filtered = issues.filter(issue => (category === '전체' || issue.category === category) &&
    ['title', 'category', 'summary', 'indicator', 'concept'].some(field => issue[field].toLocaleLowerCase('ko').includes(search)));
  return <><div className="page-heading"><h1>{page === 'issues' ? '경제 이슈 둘러보기' : '토론·투표'}</h1></div>
    <div className="filters"><label>이슈 검색<input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="금리, AI, 환율 등" /></label>
      <label>분야<select value={category} onChange={event => setCategory(event.target.value)}>{categories.map(name => <option key={name}>{name}</option>)}</select></label></div>
    <IssueList issues={filtered} stage={page === 'debates' ? 'debate' : 'brief'} {...actions} />
  </>;
}

function Learning({ issues, activity, ...actions }) {
  const history = new Set([...activity.read, ...Object.keys(activity.votes), ...Object.keys(activity.posts)]);
  const stats = [['학습 이슈', activity.read.length], ['저장한 이슈', activity.saved.length],
    ['투표 참여', Object.keys(activity.votes).length],
    ['작성한 의견', Object.values(activity.posts).reduce((count, posts) => count + posts.length, 0)]];
  return <><div className="page-heading"><h1>내 학습</h1><p>현재 브라우저의 학습 기록입니다.</p></div>
    <dl className="stats">{stats.map(([label, value]) => <div className="card" key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    <div className="section-heading"><h2>저장한 이슈</h2></div>
    <IssueList issues={issues.filter(issue => activity.saved.includes(issue.id))} activity={activity} {...actions} />
    <div className="section-heading"><h2>최근 학습 활동</h2></div>
    <IssueList issues={issues.filter(issue => history.has(issue.id))} activity={activity} {...actions} />
  </>;
}

function App() {
  const [route, setRoute] = useState(readRoute);
  const [data, setData] = useState(null);
  const [activity, setActivity] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [lookedUpIssue, setLookedUpIssue] = useState(null);
  const inFlight = useRef(false);
  const readAttempt = useRef(null);

  useEffect(() => {
    function navigate() {
      setRoute(readRoute());
      setNotice(null);
      window.scrollTo(0, 0);
    }
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let loaded = false;
    let refreshing = false;
    async function refresh() {
      if (refreshing || (loaded && document.hidden)) return;
      refreshing = true;
      try {
        const result = await request('/bootstrap', 'GET', undefined, controller.signal);
        setData(current => {
          if (current?.news.collected_at === result.news.collected_at) return current;
          const { id } = readRoute();
          const openIssue = current?.issues.find(item => item.id === id) ??
            current?.archived_issues?.find(item => item.id === id);
          if (openIssue && ![...result.issues, ...result.archived_issues].some(item => item.id === id)) {
            return { ...result, archived_issues: [...result.archived_issues, openIssue] };
          }
          return result;
        });
        if (!loaded) setActivity(result.activity);
        loaded = true;
      } catch (error) {
        if (!loaded && error.name !== 'AbortError') {
          setLoadError('서버에 연결할 수 없습니다. FastAPI가 실행 중인지 확인해 주세요.');
        }
      } finally {
        refreshing = false;
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 60_000);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [reload]);

  async function mutate(path, body, { method = 'PUT', message = '', silent = false } = {}) {
    if (inFlight.current) return false;
    inFlight.current = true;
    setBusy(true);
    if (!silent) setNotice(null);
    try {
      setActivity(await request(path, method, body));
      if (message) setNotice({ message });
      return true;
    } catch (error) {
      setNotice({ message: error.message === 'Failed to fetch' ? '서버에 연결할 수 없습니다.' : error.message, error: true });
      return false;
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  const knownIssue = route.page === 'issue' &&
    (data?.issues.find(item => item.id === route.id) ?? data?.archived_issues?.find(item => item.id === route.id));
  const isNewsRoute = route.page === 'issue' && /^news-[0-9a-f]{24}-[0-9a-f]{12}$/.test(route.id);
  const canLookupIssue = Boolean(data && isNewsRoute && !knownIssue);
  useEffect(() => {
    if (!canLookupIssue) return;
    const controller = new AbortController();
    request(`/issues/${route.id}`, 'GET', undefined, controller.signal).then(result => {
      setLookedUpIssue({ id: route.id, issue: result });
    }).catch(error => {
      if (error.name !== 'AbortError') setLookedUpIssue({ id: route.id });
    });
    return () => controller.abort();
  }, [canLookupIssue, route.id]);
  const issue = knownIssue || (canLookupIssue && lookedUpIssue?.id === route.id && lookedUpIssue.issue);
  const lookingUp = canLookupIssue && lookedUpIssue?.id !== route.id;
  useEffect(() => {
    if (!issue || route.stage !== 'compare') {
      readAttempt.current = null;
    } else if (activity && !busy && !activity.read.includes(issue.id) && readAttempt.current !== issue.id) {
      readAttempt.current = issue.id;
      void mutate(`/issues/${issue.id}/read`, { active: true }, { silent: true });
    }
  }, [issue, route.stage, activity, busy]);

  const actions = { activity, busy, mutate };
  return <><header className="header"><div className="shell header-inner">
    <a className="brand" href="#/home"><span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>FIN<span>SCENARIO</span></a>
    <nav className="nav" aria-label="주 메뉴">{Object.entries(pages).map(([key, name]) =>
      <a href={`#/${key}`} aria-current={route.page === key ? 'page' : undefined} key={key}>{name}</a>)}</nav>
  </div></header>
    <main className="shell" id="main">
      {!data && (loadError ? <div className="card" role="alert"><p>{loadError}</p><button className="primary" onClick={() => {
        setLoadError(''); setReload(value => value + 1);
      }}>다시 연결</button></div> : <p role="status">이슈를 불러오는 중입니다.</p>)}
      {notice && <p className={`notice ${notice.error ? 'error' : ''}`} role={notice.error ? 'alert' : 'status'}>{notice.message}</p>}
      {data && route.page === 'home' && <Home data={data} {...actions} />}
      {data && ['issues', 'debates'].includes(route.page) && <Browse key={route.page} issues={data.issues} page={route.page} {...actions} />}
      {data && route.page === 'me' && <Learning issues={[...data.issues, ...(data.archived_issues ?? [])]} {...actions} />}
      {data && issue && <IssuePage issue={issue} route={route} {...actions} />}
      {lookingUp && <p role="status">이전 뉴스 이슈를 불러오는 중입니다.</p>}
      {data && !Object.hasOwn(pages, route.page) && !issue && !lookingUp && <div className="card"><h1>페이지를 찾을 수 없습니다.</h1><a href="#/issues">이슈 탐색</a></div>}
    </main>
    <footer><div className="shell footer-inner"><strong>FINSCENARIO</strong><span>경제 시나리오 학습 · 학교 프로젝트</span></div></footer>
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
