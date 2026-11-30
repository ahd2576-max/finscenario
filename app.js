const icons = {
  search:'<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/>',
  user:'<circle cx="12" cy="8" r="3"/><path d="M5 20v-2a7 7 0 0 1 14 0v2"/>',
  bookmark:'<path d="M6 4h12v16l-6-4-6 4z"/>',
  clock:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>',
  book:'<path d="M12 6v14M3 5c4-1 6 0 9 2 3-2 5-3 9-2v13c-4-1-6 0-9 2-3-2-5-3-9-2z"/>',
  compare:'<path d="M12 20V9m0 6-6-5V5m6 10 6-5V5"/><circle cx="6" cy="4" r="1.5"/><circle cx="18" cy="4" r="1.5"/>',
  chat:'<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8m-8 3h5"/>',
  chart:'<path d="M4 4v16h16M8 15l4-4 3 2 5-6"/>',
  calendar:'<rect x="4" y="6" width="16" height="14" rx="2"/><path d="M8 4v4m8-4v4M4 11h16"/>',
  bars:'<path d="M4 20h16M7 16v-4m5 4V8m5 8V4"/>'
}
const icon = name => '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">' + icons[name] + '</svg>'
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]))
const main = document.querySelector('main')
const nav = document.querySelector('#nav')
const dialog = document.querySelector('#search-dialog')
const query = document.querySelector('#query')
const {issues, date, label} = repository.edition()
const activity = repository.activity
const tabs = [['brief','이슈 이해'],['scenarios','시나리오 비교'],['debate','토론·투표'],['impact','파급효과·검증']]
const types = ['공식 통계','언론 보도','전문가 의견','경제적 인과관계','논리적 추론','개인 경험']
const slug = (issue, tab = 'brief') => '#issue/' + issue.id + '/' + tab
const button = (href, label, kind = 'primary') => '<a class="btn ' + kind + '" href="' + href + '">' + label + '</a>'
const readTime = issue => '<span class="time">' + icon('clock') + ' ' + issue.minutes + '분 학습</span>'
const chip = (label, kind = '') => '<span class="chip ' + kind + '">' + label + '</span>'
const saveButton = issue => {
  const saved = activity().saved.includes(issue.id)
  return '<button class="icon-button save' + (saved ? ' marked' : '') + '" data-action="save" data-id="' + issue.id + '" aria-pressed="' + saved + '" aria-label="' + (saved ? '저장 해제' : '이슈 저장') + '" title="' + (saved ? '저장 해제' : '이슈 저장') + '">' + icon('bookmark') + '</button>'
}

document.querySelector('#search-button').innerHTML = icon('search')
document.querySelector('.profile').innerHTML = icon('user')

function card(issue) {
  return '<article class="issue-card"><a class="cover photo-' + issue.image + '" href="' + slug(issue) + '" tabindex="-1" aria-hidden="true"></a><div class="card-body"><div class="card-meta">' + chip(issue.category) + readTime(issue) + '</div><h3><a href="' + slug(issue) + '">' + issue.title + '</a></h3><p>' + issue.summary + '</p><div class="card-foot">' + button(slug(issue), '이슈 살펴보기', 'text-btn') + saveButton(issue) + '</div></div></article>'
}

function home() {
  const featured = issues[0]
  const routeSteps = [['book','이슈 이해하기','핵심 사실과 인과관계 확인', 'brief'],['compare','시나리오 비교하기','선택지별 전제와 위험 비교','scenarios'],['chat','토론하고 투표하기','주장과 근거를 남겨 참여','debate'],['chart','파급효과 확인하기','경제에 미칠 영향과 검증 지표 탐색','impact']]
  return `<section class="home-heading"><div><div class="edition"><span></span> 경제 시나리오 학습</div><h1>오늘의 경제 이슈</h1><p>뉴스의 맥락을 이해하고, 가능한 미래를 직접 탐구해 보세요.</p></div><div class="date">${icon('calendar')} <time datetime="2026-11-28">${date}</time><span>${label}</span></div></section>
    <div class="home-grid">
      <section class="hero photo-${featured.image}" aria-labelledby="featured">
        <div class="hero-content"><div class="hero-tags">${chip('대표 이슈','accent')} ${chip(featured.category,'glass')} ${chip('가상 학습 사례','glass')}</div>
        <h2 id="featured">${featured.title.split(', ').join(',<br>')}</h2><p>${featured.challenge.split('. ').join('.<br>')}</p>
        <div class="hero-actions">${button(slug(featured),'이슈 살펴보기','hero-btn')} ${readTime(featured)}</div></div>
      </section>
      <aside class="learning" aria-labelledby="learning-title"><div class="learning-top"><div class="heading-icon">${icon('book')}</div><div><h2 id="learning-title">학습 가이드</h2><p>이슈 하나를 깊이 이해하는 네 단계</p></div></div>
      <ol>${routeSteps.map(([glyph,title,subtitle,target]) => `<li><a href="${slug(featured,target)}"><span class="step-icon">${icon(glyph)}</span><span><strong>${title}</strong><small>${subtitle}</small></span></a></li>`).join('')}</ol></aside>
    </div>
    <section class="top-issues"><div class="section-head"><div><h2>관심 이슈 <span>TOP 5</span></h2><p>경제를 움직이는 다섯 가지 주제를 만나보세요.</p></div>${button('#issues','전체 이슈 보기','outline')}</div>
    <div class="card-grid">${issues.map(card).join('')}</div><p class="subtle rank-note">시연용 편성 순서입니다. 실제 서비스에서는 조회 순위, 반응, 보도 범위, 경제·사회적 연관성을 종합합니다.</p></section>`
}

function library(category) {
  return `<section class="page-head"><div class="edition"><span></span> 이슈 아카이브</div><h1>경제 이슈 둘러보기</h1><p>관심 있는 분야를 골라 사례를 살펴보세요.</p></section>
  <nav class="filters" aria-label="분야 선택">${['전체', ...issues.map(issue => issue.category)].map((name,index) => `<a class="filter ${category === index ? 'active' : ''}" href="#issues${index ? '/' + index : ''}" ${category === index ? 'aria-current="page"' : ''}>${name}</a>`).join('')}</nav>
  <div class="card-grid">${issues.filter((_, index) => !category || index === category - 1).map(card).join('')}</div>`
}

function issuePage(issue, tab) {
  const sections = {brief, scenarios, debate, impact}
  return `<div class="breadcrumb"><a href="#issues">이슈 탐색</a><span aria-hidden="true">/</span><span>${issue.category}</span></div>
  <section class="issue-banner photo-${issue.image}"><div>${chip('가상 학습 사례','accent')} ${readTime(issue)}<h1>${issue.title}</h1><p>${issue.summary}</p></div>${saveButton(issue)}</section>
  <nav class="tabs" aria-label="학습 단계">${tabs.map(([id,title]) => `<a href="${slug(issue,id)}" ${tab === id ? 'aria-current="page"' : ''}>${title}</a>`).join('')}</nav>
  ${sections[tab](issue)}`
}

function brief(issue) {
  return `<div class="detail-grid"><div>
    <section class="panel"><h2>어떤 결정을 내려야 할까요?</h2><p class="lead">${issue.challenge}</p>
    <h3>상황의 흐름</h3><ol class="timeline">${issue.timeline.map(([title,body]) => `<li><strong>${title}</strong><p>${body}</p></li>`).join('')}</ol></section>
    <section class="panel"><h2>누가 영향을 받나요?</h2><div class="actor-grid">${issue.actors.map(([title,body]) => `<div><strong>${title}</strong><p>${body}</p></div>`).join('')}</div></section>
  </div><aside>
    <section class="panel side"><h2>핵심 경제 개념</h2>${chip(issue.concept,'mint')}<p>${issue.definition}</p></section>
    <section class="panel side"><h2>배경 사실과 출처</h2><ul class="fact-list">${issue.facts.map(fact => `<li>${fact}</li>`).join('')}</ul><a class="source" href="${issue.source[1]}" target="_blank" rel="noreferrer">${issue.source[0]}</a><p class="subtle">${issue.source[2]}</p></section>
    <button class="btn primary wide" data-action="read" data-id="${issue.id}">시나리오 비교 시작</button>
  </aside></div>`
}

function flow(chain) {
  return '<ol class="flow">' + chain.split('|').map(step => '<li>' + step + '</li>').join('') + '</ol>'
}

function scenarios(issue) {
  return `<section class="page-section"><h2>어떤 선택을 하시겠습니까?</h2><p>각 선택의 전제가 성립할 때 발생할 수 있는 경로입니다.</p>
  <div class="scenario-grid">${issue.scenarios.map(([title,goal,assumption,chain,risk,counter], index) => `<article class="panel scenario"><div class="scenario-letter">${'ABC'[index]}</div><h3>${title}</h3><p>${goal}</p><dl><dt>성립 전제</dt><dd>${assumption}</dd><dt>가능한 전개</dt><dd>${flow(chain)}</dd><dt>실패 조건</dt><dd>${risk}</dd><dt>검토할 변수</dt><dd>${counter}</dd></dl><button type="button" class="btn outline" data-action="choose" data-id="${issue.id}" data-index="${index}">이 관점에서 토론하기</button></article>`).join('')}</div></section>`
}

const example = {
  rates: [1,'물가와 가계 신용을 한 번 더 확인한 뒤 결정하겠습니다.','금리 인하가 대출금리에 전달되더라도 증가한 유동성이 기업 투자보다 기존 주택 매수에 먼저 흘러갈 수 있습니다.','근원물가와 가계대출이 모두 둔화하면 인하 쪽으로 의견을 바꾸겠습니다.'],
  chips: [1,'장기 계약에 맞춰 생산 능력을 확대해야 합니다.','설비 고정비가 먼저 발생하므로 계약이 짧으면 수요 둔화 시 현금흐름이 급격히 악화될 수 있습니다.','여러 고객과 다년 계약이 체결되면 증설을 앞당길 수 있습니다.'],
  trade: [1,'공급업체별로 원재료의 원산지까지 확인해야 합니다.','다른 국가에 있는 공급업체도 같은 핵심 소재를 같은 국가에서 조달하면 충격이 동시에 전달됩니다.','공통 위험이 낮은 공급사가 품질 기준을 충족하는지 확인해야 합니다.'],
  power: [1,'시간을 옮길 수 있는 연산부터 수요 반응 계약을 적용해야 합니다.','전력 사용 시간대를 옮기면 총 사용량이 같아도 특정 시간의 계통 혼잡을 완화할 수 있습니다.','즉시 응답이 필요한 연산 비중을 먼저 확인해야 합니다.'],
  housing: [2,'접근성이 좋은 유휴 건물의 용도 전환을 우선 검토해야 합니다.','통근 여건이 개선되면 같은 임대료로 실제로 선택할 수 있는 주거 범위가 넓어집니다.','구조 안전과 전환 원가가 신축 대비 유리해야 합니다.']
}
const seedVotes = [14,21,9]
let pendingChoice = null
let responseTarget = null
const options = (issue, selected) => '<option value="">선택해 주세요</option>' + issue.scenarios.map(([title],index) => '<option value="' + index + '"' + (selected === index ? ' selected' : '') + '>' + 'ABC'[index] + ' · ' + title + '</option>').join('') + '<option value="new">새로운 대안 제안</option>'

function postCard(post, issue, comments = []) {
  const helpful = activity().helpful.includes(post.id)
  const label = post.scenario === 'new' ? '새로운 대안' : ('ABC'[post.scenario] + ' · ' + issue.scenarios[post.scenario][0])
  return `<article class="post" id="post-${post.id}"><div class="post-meta">${chip(label)}<span>${post.example ? '시연용 의견' : '나의 의견'}</span></div><h3>${esc(post.claim)}</h3><dl><dt>근거 · ${esc(post.type)}</dt><dd>${esc(post.evidence)}</dd>
  ${post.risk ? '<dt>예상 위험 및 반론</dt><dd>' + esc(post.risk) + '</dd>' : ''}
  ${post.condition ? '<dt>성립 조건</dt><dd>' + esc(post.condition) + '</dd>' : ''}
  ${post.change ? '<dt>의견 변경 조건</dt><dd>' + esc(post.change) + '</dd>' : ''}</dl>
  ${post.source ? '<a class="source" target="_blank" rel="noreferrer" href="' + esc(post.source) + '">근거 자료 열기</a>' : ''}
  <div class="post-actions"><button type="button" class="btn outline" data-action="helpful" data-id="${post.id}" aria-pressed="${helpful}">유용한 근거 ${helpful ? '1' : '0'}</button><button type="button" class="btn text-btn" data-action="reply" data-id="${post.id}">반론 작성</button></div>
  ${comments.length ? '<div class="replies">' + comments.map(comment => postCard(comment, issue, activity().posts.filter(child => child.parent === comment.id))).join('') + '</div>' : ''}</article>`
}

function debate(issue) {
  const [scenario,claim,evidence,change] = example[issue.id]
  const id = 'sample-' + issue.id
  const posts = activity().posts.filter(post => post.issue === issue.id)
  const vote = activity().votes[issue.id]
  const closed = activity().closed[issue.id]
  const counts = seedVotes.map((count, index) => count + Number(vote === index))
  const total = counts.reduce((sum,count) => sum + count,0)
  const isClosed = Boolean(closed)
  const reply = responseTarget && responseTarget.issue === issue.id ? responseTarget.id : null
  return `<div class="detail-grid"><div><section class="panel">
    <h2>근거로 토론하기</h2><p>선택한 가설을 지지하는 이유와 의견이 바뀔 조건을 공유하세요.</p>
    <form id="post-form" data-issue="${issue.id}">
      <div id="reply-status" ${reply ? '' : 'hidden'}>반론 작성 중 <button type="button" class="btn text-btn" data-action="cancel-reply">취소</button></div>
      <label>지지 시나리오 또는 새 대안 <select name="scenario" required>${options(issue,pendingChoice?.issue === issue.id ? pendingChoice.index : undefined)}</select></label>
      <label>핵심 주장 <input name="claim" required maxlength="140" placeholder="어떤 판단을 내렸나요?"></label>
      <label>근거 <textarea name="evidence" required maxlength="1500" rows="4" placeholder="어떤 경로를 통해 그 결과가 나온다고 보나요?"></textarea></label>
      <div class="form-grid"><label>근거 유형 <select name="type" required><option value="">선택해 주세요</option>${types.map(type => '<option>' + type + '</option>').join('')}</select></label>
      <label>자료 출처 URL <input type="url" name="source" maxlength="500" placeholder="https://"></label></div>
      <label class="checkline"><input type="checkbox" name="external"> 외부 기사나 자료를 인용했어요</label>
      <details><summary>반론과 성립 조건 추가</summary><label>예상 위험 및 반론 <input name="risk" maxlength="500"></label><label>주장 성립 조건 <input name="condition" maxlength="500"></label><label>의견 변경 조건 <input name="change" maxlength="500"></label></details>
      <button class="btn primary" type="submit">의견 등록</button>
    </form>
  </section><section class="panel"><h2>토론 의견</h2>
    ${posts.filter(post => !post.parent).map(post => postCard(post,issue,posts.filter(comment => comment.parent === post.id))).join('')}
    ${postCard({id,scenario,claim,evidence,change,type:'경제적 인과관계', example:true},issue,posts.filter(post => post.parent === id))}
  </section></div>
  <aside><section class="panel side vote-panel"><h2>시나리오 투표</h2><p>${isClosed ? '시연 투표 마감 · 선정 결과 공개' : '한 가지 시나리오를 선택해 투표하세요.'}</p>
  <form id="vote-form" data-issue="${issue.id}"><fieldset ${isClosed ? 'disabled' : ''}><legend class="sr-only">지지하는 시나리오</legend>
  ${issue.scenarios.map(([title],index) => `<label class="vote-option"><input name="vote" type="radio" value="${index}" ${vote === index ? 'checked' : ''} required> <span>${'ABC'[index]} · ${title}</span></label>`).join('')}</fieldset>
  ${isClosed ? button(slug(issue,'impact'),'선정 시나리오 분석 보기') : '<button type="submit" class="btn primary wide">' + (vote !== undefined ? '투표 변경' : '투표하기') + '</button>'}</form>
  <div class="results"><h3>${isClosed ? '최종 집계' : '현재 집계'}</h3><p class="subtle">시연 집계 · 참여 ${total}명</p>${counts.map((count,index) => `<div class="result"><div><span>${'ABC'[index]} · ${issue.scenarios[index][0]}</span><b>${Math.round(count / total * 100)}% · ${count}표</b></div><meter max="${total}" value="${count}" aria-label="${issue.scenarios[index][0]} 득표수">${count}</meter></div>`).join('')}</div>
  <p class="subtle">득표율은 참가자의 선택 비율입니다.</p>
  ${isClosed ? '' : '<button class="btn text-btn" data-action="close-vote" data-id="' + issue.id + '">시연 투표 마감 및 결과 보기</button>'}</section></aside></div>`
}

function impact(issue) {
  const closed = Boolean(activity().closed[issue.id])
  const vote = activity().votes[issue.id]
  const counts = seedVotes.map((count,index) => count + Number(vote === index))
  const winner = counts.indexOf(Math.max(...counts))
  const [title,goal,assumption,chain,risk,counter] = issue.scenarios[winner]
  return `<div class="detail-grid"><div>
  <section class="panel"><div class="card-meta">${chip(closed ? '투표 선정 시나리오' : '시연 분석 미리보기','mint')} <span class="subtle">시연 집계 ${counts[winner]}표</span></div><h2>${title}</h2><p>${goal}</p>
  <h3>파급효과가 발생하는 조건</h3><p>${assumption}</p>${flow(chain)}
  <div class="actor-grid outcomes"><div><strong>전달이 약해지는 경로</strong><p>${risk}</p></div><div><strong>달라질 수 있는 경로</strong><p>${counter}</p></div></div>
  <h3>시점별로 확인할 영향</h3><ol class="timeline">${impactGuide[issue.id].map(([period, detail]) => `<li><strong>${period}</strong><p>${detail}</p></li>`).join('')}</ol></section>
  <section class="panel"><h2>산업·자산과 기업 재무</h2><dl class="analysis-list"><dt>검토 대상</dt><dd>${issue.asset}</dd><dt>기업에서 확인할 지표</dt><dd>${issue.company}</dd><dt>기업별 재무 평가</dt><dd>${chip('평가 불가')} 비교할 기업·공시 기간과 연결 재무제표를 확보한 뒤 산출합니다.</dd></dl><a class="source" href="https://dart.fss.or.kr/" target="_blank" rel="noreferrer">DART 공시 자료 확인</a></section></div>
  <aside><section class="panel side"><h2>사후 검증</h2>${chip('실측 자료 미연동')}<dl class="analysis-list"><dt>추적할 지표</dt><dd>${issue.indicator}</dd><dt>검증할 질문</dt><dd>전제가 충족됐나요? 직접 영향과 후속 영향은 예상한 방향으로 움직였나요?</dd><dt>검증 상태</dt><dd>평가 보류</dd></dl><a class="source" href="${issue.source[1]}" target="_blank" rel="noreferrer">${issue.source[0]}</a></section>
  <section class="panel side"><h2>다른 선택지도 살펴보기</h2><p>투표에 참여한 소수의 관점과 다른 전개 가능성을 비교할 수 있습니다.</p>${button(slug(issue,'scenarios'),'전체 시나리오 비교','outline')}${closed ? '<button class="btn text-btn" data-action="reopen-vote" data-id="' + issue.id + '">시연 투표 다시 열기</button>' : ''}</section></aside></div>`
}

function community() {
  return `<section class="page-head"><div class="edition"><span></span> 근거 중심 토론</div><h1>토론·투표</h1><p>이슈를 고르고, 자신의 판단을 뒷받침하는 근거를 공유하세요.</p></section>
  <div class="list-panel">${issues.map(issue => `<article class="listing"><div>${chip(issue.category)}<h2>${issue.title}</h2><p>${issue.summary}</p></div>${button(slug(issue,'debate'),activity().closed[issue.id] ? '집계 확인' : '토론·투표 참여','outline')}</article>`).join('')}</div>`
}

function myPage() {
  const state = activity()
  const saved = issues.filter(issue => state.saved.includes(issue.id))
  const history = issues.filter(issue => state.read.includes(issue.id) || state.votes[issue.id] !== undefined || state.posts.some(post => post.issue === issue.id))
  return `<section class="page-head"><div class="edition"><span></span> 학습 기록</div><h1>내 학습</h1><p>이 브라우저에서 저장한 이슈와 참여 기록을 확인하세요.</p></section>
  <div class="stats">${[['학습 이슈',state.read.length],['저장한 이슈',saved.length],['투표 참여',Object.keys(state.votes).length],['작성한 의견',state.posts.length]].map(([label,value]) => `<div class="panel"><span>${label}</span><strong>${value}</strong></div>`).join('')}</div>
  <section class="top-issues"><div class="section-head"><h2>저장한 이슈</h2></div>${saved.length ? '<div class="card-grid">' + saved.map(card).join('') + '</div>' : '<div class="panel empty">이슈의 북마크 버튼을 누르면 이곳에 표시됩니다. ' + button('#issues','이슈 탐색','outline') + '</div>'}</section>
  <section class="top-issues"><div class="section-head"><h2>최근 학습 활동</h2></div><div class="list-panel">${history.length ? history.map(issue => `<article class="listing"><div><h3>${issue.title}</h3><p>${[state.read.includes(issue.id) && '시나리오 학습', state.votes[issue.id] !== undefined && '투표 완료', state.posts.some(post => post.issue === issue.id) && '토론 참여'].filter(Boolean).join(' · ')}</p></div>${button(slug(issue),'이슈 다시 보기','outline')}</article>`).join('') : '<div class="panel empty">학습을 시작하면 이곳에 활동이 표시됩니다.</div>'}</div></section>`
}

function render({scroll = false} = {}) {
  const [page,id,tabId] = (location.hash.slice(1) || 'home').split('/')
  const issue = issues.find(item => item.id === id)
  const tab = tabs.some(([key]) => key === tabId) ? tabId : 'brief'
  const view = page === 'issue' && issue ? issuePage(issue,tab) : page === 'issues' ? library(Math.max(0,Math.min(issues.length, Number(id) || 0))) : page === 'debates' ? community() : page === 'me' ? myPage() : home()
  const active = page === 'issue' ? 'issues' : page
  nav.innerHTML = [['home','홈'],['issues','이슈 탐색'],['debates','토론·투표'],['me','내 학습']].map(([key,label]) => `<a href="#${key}" ${active === key ? 'aria-current="page"' : ''}>${label}</a>`).join('')
  main.innerHTML = view
  document.title = (issue?.title || ({issues:'이슈 탐색',debates:'토론·투표',me:'내 학습'}[page] || '경제 시나리오 학습')) + ' | FINSCENARIO'
  if (scroll) {
    main.focus({preventScroll:true})
    window.scrollTo(0,0)
  }
}

let toastTimer
function status(message) {
  const toast = document.querySelector('#toast')
  toast.textContent = message
  toast.classList.add('visible')
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => toast.classList.remove('visible'), 3000)
}

function save(change, message) {
  const persisted = repository.update(change)
  status(persisted ? message : message + ' 새로고침하면 기록이 사라질 수 있습니다.')
}

function showSearch() {
  const search = query.value.trim().toLocaleLowerCase()
  const filtered = issues.filter(issue => [issue.title,issue.category,issue.summary,issue.indicator,issue.concept].join(' ').toLocaleLowerCase().includes(search))
  document.querySelector('#search-results').innerHTML = filtered.length ? filtered.map(issue => `<a href="${slug(issue)}">${chip(issue.category)}<strong>${issue.title}</strong></a>`).join('') : '<p>일치하는 이슈가 없습니다.</p>'
}
query.addEventListener('input',showSearch)
dialog.addEventListener('click', event => {
  if (event.target.closest('#search-results a')) {
    dialog.close()
    if (event.target.closest('a').hash === location.hash) main.focus()
    return
  }
  if (event.target === dialog) {
    const bounds = dialog.getBoundingClientRect()
    if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close()
  }
})

function replyUI(id) {
  const form = document.querySelector('#post-form')
  responseTarget = id ? { issue:form.dataset.issue,id } : null
  document.querySelector('#reply-status').hidden = !id
  if (id) form.elements.claim.focus()
}

document.addEventListener('click', event => {
  const control = event.target.closest('[data-action]')
  if (!control) return
  const {action,id,index} = control.dataset
  const issue = issues.find(item => item.id === id)
  if (action === 'search') {
    query.value = ''
    showSearch()
    dialog.showModal()
    query.focus()
  }
  if (action === 'close') dialog.close()
  if (action === 'save') {
    const exists = activity().saved.includes(id)
    save(state => { state.saved = exists ? state.saved.filter(item => item !== id) : [...state.saved,id] }, exists ? '저장을 해제했습니다.' : '내 학습에 저장했습니다.')
    if (location.hash === '#me') {
      render()
      main.focus({preventScroll:true})
    } else {
      document.querySelectorAll('[data-action="save"][data-id="' + id + '"]').forEach(item => {
        item.classList.toggle('marked',!exists)
        item.setAttribute('aria-pressed',String(!exists))
        item.setAttribute('aria-label',exists ? '이슈 저장' : '저장 해제')
        item.title = item.getAttribute('aria-label')
      })
    }
  }
  if (action === 'read') {
    if (!activity().read.includes(id)) repository.update(state => { if (!state.read.includes(id)) state.read.push(id) })
    location.hash = slug(issue,'scenarios')
  }
  if (action === 'choose') {
    pendingChoice = {issue:id,index:Number(index)}
    location.hash = slug(issue,'debate')
  }
  if (action === 'reply') replyUI(id)
  if (action === 'cancel-reply') replyUI(null)
  if (action === 'helpful') {
    const exists = activity().helpful.includes(id)
    save(state => { state.helpful = exists ? state.helpful.filter(item => item !== id) : [...state.helpful,id] }, exists ? '반응을 취소했습니다.' : '유용한 근거로 표시했습니다.')
    control.textContent = '유용한 근거 ' + (exists ? '0' : '1')
    control.setAttribute('aria-pressed',String(!exists))
  }
  if (action === 'reopen-vote') {
    save(state => { delete state.closed[id] }, '시연 투표를 다시 열었습니다.')
    location.hash = slug(issue,'debate')
  }
  if (action === 'close-vote') {
    save(state => { state.closed[id] = true }, '시연 투표를 마감했습니다.')
    location.hash = slug(issue,'impact')
  }
})

document.addEventListener('submit', event => {
  const form = event.target
  if (!['post-form','vote-form'].includes(form.id)) return
  event.preventDefault()
  const issue = issues.find(item => item.id === form.dataset.issue)
  const data = new FormData(form)
  if (form.id === 'vote-form') {
    if (!activity().closed[issue.id]) {
      save(state => { state.votes[issue.id] = Number(data.get('vote')) }, '투표를 반영했습니다.')
      render()
      document.querySelector('#vote-form button')?.focus({preventScroll:true})
    }
    return
  }
  const fields = Object.fromEntries([...data].map(([key,value]) => [key,value.trim()]))
  for (const key of ['claim','evidence','source']) {
    const field = form.elements[key]
    const message = key === 'source'
      ? (fields.external && !fields.source ? '인용한 자료의 출처 URL을 입력해 주세요.' : fields.source && !/^https?:\/\//i.test(fields.source) ? 'http 또는 https 주소를 입력해 주세요.' : '')
      : !fields[key] ? '공백 이외의 내용을 입력해 주세요.' : ''
    field.setCustomValidity(message)
    if (message) { field.reportValidity(); return }
  }
  const id = crypto.randomUUID()
  const post = {
    id, issue:issue.id, scenario:fields.scenario === 'new' ? 'new' : Number(fields.scenario), type:fields.type,
    claim:fields.claim,evidence:fields.evidence,source:fields.source,risk:fields.risk,condition:fields.condition,change:fields.change,
    parent: responseTarget?.issue === issue.id ? responseTarget.id : null
  }
  save(state => { state.posts.unshift(post) }, '토론 의견을 등록했습니다.')
  responseTarget = null
  pendingChoice = null
  render()
  const posted = document.querySelector('#post-' + id)
  posted.tabIndex = -1
  posted.focus({preventScroll:true})
  posted.scrollIntoView({block:'center'})
})
document.addEventListener('input', event => {
  const form = event.target.form
  if (form?.id === 'post-form') {
    event.target.setCustomValidity('')
    if (event.target.name === 'external') form.elements.source.setCustomValidity('')
  }
})

window.addEventListener('hashchange', () => {
  if (location.hash === '#main') return
  responseTarget = null
  const requested = location.hash.split('/')
  if (requested[2] !== 'debate' || requested[1] !== pendingChoice?.issue) pendingChoice = null
  if (requested[0] === '#issue' && requested[2] === 'scenarios' && issues.some(issue => issue.id === requested[1]) && !activity().read.includes(requested[1])) {
    repository.update(state => { if (!state.read.includes(requested[1])) state.read.push(requested[1]) })
  }
  render({scroll:true})
})
render()
