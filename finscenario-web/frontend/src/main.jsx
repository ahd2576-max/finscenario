import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArticleNotes, useArticleNotes } from './article-notes.jsx';
import './style.css';

const pages = { home: '홈', issues: '기사 탐색', me: '내 학습' };
const articleLink = id => `#/article/${id}`;
const articleId = /^[0-9a-f]{24}$/;
const articleTopic = article => article.topic || article.category;

async function request(path, { method = 'GET', body, signal } = {}) {
  const options = { method, signal, cache: 'no-store' };
  if (body !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(`/api${path}`, options);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(typeof data?.detail === 'string' ? data.detail :
      response.status === 422 ? '질문의 길이와 입력 내용을 확인해 주세요.' : '서버 응답을 받지 못했습니다.');
  }
  return data;
}

function routeFromHash() {
  const [page = 'home', id = ''] = location.hash.slice(2).split('/').filter(Boolean);
  if (page === 'issue') {
    const oldId = /^news-([0-9a-f]{24})-[0-9a-f]{12}$/.exec(id);
    if (oldId) return { page: 'article', id: oldId[1] };
  }
  return { page, id };
}

function dateLabel(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul', dateStyle: 'medium', timeStyle: 'short',
  }).format(date);
}

function ArticleMeta({ article }) {
  return <p className="meta">{[articleTopic(article), article.source, dateLabel(article.published_at)].filter(Boolean).join(' · ')}</p>;
}

function Cover({ article, className = '', eager = false }) {
  const [failed, setFailed] = useState(false);
  if (!article.image || failed) return null;
  return <img className={className} src={article.image} alt="" loading={eager ? 'eager' : 'lazy'}
    referrerPolicy="no-referrer" onError={() => setFailed(true)} />;
}

function ArticleList({ articles, empty = '표시할 기사가 없습니다.' }) {
  if (!articles.length) return <p className="empty">{empty}</p>;
  return <div className="grid">{articles.map(article => <article className="card news-card" key={article.id}>
    <Cover article={article} className="card-cover" />
    <div className="card-copy">
      <ArticleMeta article={article} />
      <h3><a href={articleLink(article.id)}>{article.title}</a></h3>
      <div className="card-bottom">
        <a href={articleLink(article.id)}>기사 읽기 <span aria-hidden="true">→</span></a>
        {article.body_available && <span className="body-tag">본문 제공</span>}
      </div>
    </div>
  </article>)}</div>;
}

function Home({ news }) {
  const lead = news.articles.find(article => article.category === '경제' && article.image) ??
    news.articles.find(article => article.category === '경제') ?? news.articles[0];
  return <>
    <header className="edition-masthead">
      <h1>오늘의 경제 이슈</h1>
      {news.news_date && <p>{news.news_date} 발행 기사 <span>·</span> {news.articles.length}건</p>}
    </header>
    <section className="news-edition" aria-labelledby="news-feed-title">
      <div className="section-heading"><h2 id="news-feed-title">오늘의 뉴스 화두</h2>
        {news.collected_at && <p className="meta">갱신 {dateLabel(news.collected_at)}</p>}
      </div>
      {lead && <article className="lead-story">
        <div className="lead-copy">
          <ArticleMeta article={lead} />
          <h2><a href={articleLink(lead.id)}>{lead.title}</a></h2>
          <a className="button lead-button" href={articleLink(lead.id)}>대표 기사 읽기 <span aria-hidden="true">→</span></a>
        </div>
        <Cover article={lead} className="lead-cover" eager />
      </article>}
      <ArticleList articles={news.articles.filter(article => article.id !== lead?.id)}
        empty={lead ? '오늘은 대표 기사 1건이 수집됐습니다.' : '아직 수집된 기사가 없습니다.'} />
    </section>
  </>;
}

function Browse({ articles }) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const search = query.trim().toLocaleLowerCase('ko');
  const filtered = articles.filter(article => (!category || articleTopic(article) === category)
    && [article.title, article.source, articleTopic(article)].some(value => value?.toLocaleLowerCase('ko').includes(search)));
  return <>
    <h1>기사 탐색</h1>
    <div className="filters">
      <label>기사 검색<input type="search" placeholder="기사 제목 또는 매체" value={query} onChange={event => setQuery(event.target.value)} /></label>
      <label>분야<select value={category} onChange={event => setCategory(event.target.value)}>
        <option value="">전체</option>
        {[...new Set(articles.map(articleTopic))].map(name => <option key={name}>{name}</option>)}
      </select></label>
    </div>
    <ArticleList articles={filtered} />
  </>;
}

function Learning({ data, activity }) {
  const articles = [...data.news.articles, ...data.archived_articles];
  return <>
    <h1>내 학습</h1>
    <section className="news-edition"><h2>저장한 기사</h2>
      <ArticleList articles={articles.filter(article => activity.saved.includes(article.id))} empty="저장한 기사가 없습니다." />
    </section>
    <section className="news-edition"><h2>최근 읽은 기사</h2>
      <ArticleList articles={articles.filter(article => activity.read.includes(article.id))} empty="읽은 기사가 없습니다." />
    </section>
  </>;
}

function Chat({ id, selection, useSelection, draftSelection, clearSelection, inputRef, pastedText, onAnswered, visible }) {
  const [question, setQuestion] = useState('');
  const [history, setHistory] = useState([]);
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const controller = useRef(null);
  const log = useRef(null);
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [history, pending, visible]);
  useEffect(() => {
    if (draftSelection) setQuestion(previous => previous || '선택한 문장이 무슨 뜻인가요?');
  }, [draftSelection]);

  async function ask(event) {
    event.preventDefault();
    if (!question.trim() || controller.current) return;
    const text = question.trim();
    const quoted = draftSelection;
    const current = new AbortController();
    controller.current = current;
    setPending(text);
    setError('');
    try {
      const result = await request(`/articles/${id}/chat`, {
        method: 'POST', signal: current.signal,
        body: { question: text, selection: quoted, pasted_text: pastedText, history: history.slice(-12).map(({ role, content, selection: quote }) => ({
          role, content: (quote ? `${content}\n선택한 문장: ${quote}` : content).slice(0, 1600),
        })) },
      });
      setHistory(previous => [...previous, { role: 'user', content: text, selection: quoted }, { role: 'assistant', content: result.answer }]);
      onAnswered(quoted ? `${text} ${quoted}`.slice(0, 1600) : text);
      setQuestion('');
      clearSelection();
    } catch (failure) {
      if (failure.name !== 'AbortError') setError(failure.message);
    } finally {
      controller.current = null;
      setPending('');
    }
  }

  return <section className="reader-chat" id="article-chat-panel" aria-labelledby="reader-chat-title" hidden={!visible}>
    <div className="chat-heading">
      <span className="chat-icon" aria-hidden="true">🤖</span>
      <div><h2 id="reader-chat-title">Ask me</h2>
        <p>어려운 단어나 문장을 질문하거나 본문에서 문장을 선택해 보세요.</p></div>
    </div>
    <div className="chat-history" ref={log} role="log" aria-label="기사 질문과 답변" hidden={!history.length && !pending}>
      {history.map((message, index) => <div className={`chat-message ${message.role}`} key={index}>
        <strong>{message.role === 'user' ? '내 질문' : 'AI 답변'}</strong>
        {message.selection && <blockquote>{message.selection}</blockquote>}
        <p>{message.content}</p>
      </div>)}
      {pending && <div className="chat-message user"><strong>내 질문</strong><p>{pending}</p></div>}
    </div>
    {pending && <p role="status" className="meta">답변을 작성 중입니다. 첫 질문은 모델을 여는 데 시간이 걸릴 수 있습니다.</p>}
    {error && <p role="alert" className="notice error">{error}</p>}
    <form onSubmit={ask} className="chat-form">
      {selection && !draftSelection && <button type="button" className="secondary use-selection" disabled={Boolean(pending)}
        onMouseDown={event => event.preventDefault()} onClick={useSelection}>선택한 문장으로 질문</button>}
      {draftSelection && <div className="chat-selection">
        <blockquote>{draftSelection}</blockquote>
        <button type="button" className="quiet" disabled={Boolean(pending)} onClick={clearSelection}>인용 빼기</button>
      </div>}
      <label>질문 입력
        <textarea ref={inputRef} rows={3} required maxLength={1600} value={question} disabled={Boolean(pending)}
          onChange={event => setQuestion(event.target.value)} placeholder="예: 여기서 ‘관세’가 무슨 뜻인가요?" />
      </label>
      <button type="submit" className="primary" disabled={Boolean(pending) || !question.trim()}>질문 보내기 <span aria-hidden="true">↑</span></button>
    </form>
  </section>;
}

function ReadingReport({ id, questions }) {
  const panel = useRef(null);
  const [visible, setVisible] = useState(false);
  const [sections, setSections] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: '250px' });
    observer.observe(panel.current);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController();
    setLoading(true);
    setError('');
    request(`/articles/${id}/reading-report`, {
      method: 'POST', signal: controller.signal, body: { questions },
    }).then(result => setSections(result.sections)).catch(failure => {
      if (failure.name !== 'AbortError') setError(failure.message);
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [id, questions, visible, retry]);

  return <section ref={panel} className="card reading-report" aria-labelledby="reading-report-title" aria-busy={loading}>
    <header>
      <h2 id="reading-report-title">기사 배경 리포트</h2>
      <p className="meta">공개 참고 자료에서 {questions.length ? '이미 질문한 주제와 겹치지 않는 ' : ''}기사 배경을 찾아 정리합니다.</p>
    </header>
    {loading && <p className="meta" role="status">관련 자료를 찾는 중입니다.</p>}
    {error && <div><p className="notice error" role="alert">{error}</p>
      <button type="button" className="secondary" onClick={() => setRetry(value => value + 1)}>다시 검색</button></div>}
    {!loading && sections?.length === 0 && <p className="empty">추가로 소개할 관련 배경 자료를 찾지 못했습니다.</p>}
    {sections?.map(section => <section className="report-section" key={section.heading}>
      <h3>{section.heading}</h3><p>{section.explanation}</p>
      <p className="report-check"><strong>기사와 연결해서 읽기</strong><br />{section.check}</p>
      <ul className="report-sources" aria-label="참고 출처">{section.sources.map(source =>
        <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.label} ↗</a></li>)}</ul>
    </section>)}
  </section>;
}

function Article({ id, activity, changeActivity }) {
  const [article, setArticle] = useState(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [selection, setSelection] = useState('');
  const [draftSelection, setDraftSelection] = useState('');
  const [pastedText, setPastedText] = useState('');
  const [pasteDraft, setPasteDraft] = useState('');
  const [questions, setQuestions] = useState([]);
  const [readerTool, setReaderTool] = useState('chat');
  const memo = useArticleNotes(id);
  const { automatic, addQuote } = memo;
  const drag = useRef(null);
  const articleText = useRef(null);
  const input = useRef(null);
  const readRecorded = useRef(false);
  const saved = activity.saved.includes(id);
  const context = pastedText || article?.content || article?.description;

  useEffect(() => {
    const controller = new AbortController();
    request(`/articles/${id}`, { signal: controller.signal }).then(setArticle).catch(failure => {
      if (failure.name !== 'AbortError') setError(failure.message);
    });
    return () => controller.abort();
  }, [id]);

  useEffect(() => {
    if (!article || readRecorded.current || activity.read.includes(id)) return;
    readRecorded.current = true;
    void changeActivity(id, 'read', true).catch(() => {});
  }, [article, activity.read, id, changeActivity]);

  useEffect(() => {
    function recordSelection() {
      const selected = document.getSelection();
      if (selected?.rangeCount && articleText.current?.contains(selected.getRangeAt(0).commonAncestorContainer)) {
        setSelection(selected.toString().trim());
      } else if (selected && !selected.isCollapsed) {
        setSelection('');
      }
    }
    document.addEventListener('selectionchange', recordSelection);
    return () => document.removeEventListener('selectionchange', recordSelection);
  }, []);

  useEffect(() => {
    if (readerTool !== 'notes' || !automatic) return;
    let frame;
    function finish(event) {
      const start = drag.current;
      drag.current = null;
      if (!start || event.pointerId !== start.id || Math.hypot(event.clientX - start.x, event.clientY - start.y) < 4) return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const selected = document.getSelection();
        if (selected?.rangeCount && !selected.isCollapsed && articleText.current?.contains(selected.getRangeAt(0).commonAncestorContainer)) {
          addQuote(selected.toString());
        }
      });
    }
    function cancel() {
      drag.current = null;
      cancelAnimationFrame(frame);
    }
    window.addEventListener('pointerup', finish);
    window.addEventListener('pointercancel', cancel);
    return () => {
      cancel();
      window.removeEventListener('pointerup', finish);
      window.removeEventListener('pointercancel', cancel);
    };
  }, [readerTool, automatic, addQuote]);

  async function toggleSave() {
    setSaving(true);
    setError('');
    try { await changeActivity(id, 'saved', !saved); }
    catch (failure) { setError(failure.message); }
    finally { setSaving(false); }
  }

  function useSelection() {
    setDraftSelection(selection.slice(0, 1000));
    setSelection('');
    input.current?.focus({ preventScroll: matchMedia('(min-width: 901px)').matches });
  }

  function jumpToTool(tool) {
    setReaderTool(tool);
    requestAnimationFrame(() => {
      if (tool === 'chat') input.current?.focus();
      else document.getElementById('reader-notes-title')?.focus();
    });
  }

  if (!article) return error ? <p role="alert">{error}</p> : <p role="status">기사를 불러오는 중입니다.</p>;
  const limited = !article.content || article.content_truncated;
  const bodyLabel = pastedText ? '붙여넣은 원문' : article.content
    ? article.content_truncated ? '제공된 본문 일부' : '기사 본문'
    : context ? '매체에서 제공한 기사 소개' : '기사 원문';
  return <div className="reader">
    <nav className="reader-nav" aria-label="기사 이동">
      <a href="#/home">← 뉴스 목록</a>
      <div className="reader-tool-links">
        <a href="#reader-chat-title" onClick={event => { event.preventDefault(); jumpToTool('chat'); }}>AI에 질문하기</a>
        <a href="#reader-notes-title" onClick={event => { event.preventDefault(); jumpToTool('notes'); }}>내 메모</a>
      </div>
    </nav>
    <article className="card article-reader">
      <header className="reader-heading">
        <ArticleMeta article={article} />
        <h1>{article.title}</h1>
        <div className="actions">
          <a className="button secondary" href={article.url} target="_blank" rel="noreferrer">언론사에서 원문 열기 ↗</a>
          <button type="button" className="quiet" aria-pressed={saved} disabled={saving} onClick={toggleSave}>{saved ? '저장 해제' : '기사 저장'}</button>
        </div>
      </header>
      <Cover article={article} className="reader-cover" eager />
      {error && <p role="alert" className="notice error">{error}</p>}
      <section className="reader-body">
        <div className="section-heading"><h2>{bodyLabel}</h2>
          {article.content_source === 'publisher' && !pastedText && <p className="meta">{article.source} 공개 본문</p>}
        </div>
        {context && <div className="article-text" ref={articleText} onPointerDown={event => {
          if (readerTool === 'notes' && automatic && event.pointerType === 'mouse' && event.button === 0) {
            drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
          }
        }}>{context.split(/\n\s*\n/).map((paragraph, i) =>
          <p key={i}>{paragraph}</p>)}</div>}
        {limited && !pastedText && <div className="original-note">
          <p>{article.content_truncated ? '이 화면에서는 제공된 일부 본문을 읽을 수 있습니다.' : '이 기사의 본문은 언론사에서 열 수 있습니다.'}</p>
          <a href={article.url} target="_blank" rel="noreferrer">언론사 원문에서 계속 읽기 ↗</a>
        </div>}
        {selection && readerTool === 'chat' && <button className="secondary selection-button" type="button"
          onMouseDown={event => event.preventDefault()} onClick={useSelection}>선택한 문장으로 질문</button>}
        {limited && <details className="paste-panel">
          <summary>{pastedText ? '붙여넣은 원문 수정' : '복사한 원문을 이 화면에서 읽기'}</summary>
          <form onSubmit={event => {
            event.preventDefault();
            setPastedText(pasteDraft.trim());
            setSelection('');
            setDraftSelection('');
          }}>
            <label>언론사 페이지에서 복사한 본문<textarea rows={5} maxLength={64000} value={pasteDraft}
              onChange={event => setPasteDraft(event.target.value)} placeholder="복사한 기사 원문을 붙여넣으세요." /></label>
            <div className="actions">
              <button className="secondary" disabled={!pasteDraft.trim()}>본문 표시</button>
              {pastedText && <button type="button" className="quiet" onClick={() => {
                setPastedText('');
                setPasteDraft('');
                setDraftSelection('');
              }}>붙여넣은 원문 지우기</button>}
            </div>
          </form>
        </details>}
      </section>
    </article>
    <aside className="card reader-tools" aria-label="기사 읽기 도구">
      <div className="reader-tool-switch" role="group" aria-label="도구 선택">
        <button type="button" aria-pressed={readerTool === 'chat'} aria-controls="article-chat-panel"
          onClick={() => setReaderTool('chat')}>Ask me</button>
        <button type="button" aria-pressed={readerTool === 'notes'} aria-controls="article-notes-panel"
          onClick={() => setReaderTool('notes')}>내 메모{memo.notes.length ? ` (${memo.notes.length})` : ''}</button>
      </div>
      <Chat id={id} selection={selection} useSelection={useSelection} draftSelection={draftSelection}
        clearSelection={() => setDraftSelection('')} inputRef={input} pastedText={pastedText}
        visible={readerTool === 'chat'} onAnswered={question => setQuestions(previous => [...previous, question].slice(-8))} />
      <div id="article-notes-panel" hidden={readerTool !== 'notes'}><ArticleNotes article={article} memo={memo} selection={selection} /></div>
    </aside>
    <ReadingReport id={id} questions={questions} />
  </div>;
}

function App() {
  const [route, setRoute] = useState(routeFromHash);
  const [data, setData] = useState(null);
  const [activity, setActivity] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    function navigate() {
      setRoute(routeFromHash());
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
        const result = await request('/bootstrap', { signal: controller.signal });
        setData(result);
        if (!loaded) setActivity(result.activity);
        loaded = true;
      } catch (failure) {
        if (!loaded && failure.name !== 'AbortError') setLoadError(failure.message);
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
  }, [retry]);

  async function changeActivity(id, field, active) {
    const latest = await request(`/articles/${id}/${field}`, { method: 'PUT', body: { active } });
    setActivity(previous => ({ ...previous, [field]: latest[field] }));
  }

  const articleRoute = route.page === 'article' && articleId.test(route.id);
  return <>
    <header className="header"><div className="shell header-inner">
      <a className="brand" href="#/home">
        <img className="brand-mark" src="/images/hankki-news.png" alt="" width="34" height="34" />
        한끼 뉴스
      </a>
      <nav className="nav" aria-label="주 메뉴">{Object.entries(pages).map(([key, name]) =>
        <a href={`#/${key}`} aria-current={route.page === key ? 'page' : undefined} key={key}>{name}</a>)}</nav>
    </div></header>
    <main className="shell" id="main">
      {!data && (loadError ? <div className="card" role="alert"><p>{loadError}</p><button className="primary" onClick={() => {
        setLoadError(''); setRetry(value => value + 1);
      }}>다시 연결</button></div> : <p role="status">기사를 불러오는 중입니다.</p>)}
      {data && route.page === 'home' && <Home news={data.news} />}
      {data && route.page === 'issues' && <Browse articles={data.news.articles} />}
      {data && activity && route.page === 'me' && <Learning data={data} activity={activity} />}
      {data && activity && articleRoute && <Article key={route.id} id={route.id} activity={activity} changeActivity={changeActivity} />}
      {data && !articleRoute && !Object.hasOwn(pages, route.page) && <div className="card"><h1>페이지를 찾을 수 없습니다.</h1><a href="#/home">뉴스 목록</a></div>}
    </main>
    <footer><div className="shell footer-inner"><strong>한끼 뉴스</strong><span>뉴스 읽기 · 학교 프로젝트</span></div></footer>
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
