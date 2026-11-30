import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArticleDiscussion } from './article-discussion.jsx';
import './style.css';

async function request(path, method = 'GET', body, signal) {
  const options = { method, signal, cache: 'no-store' };
  if (body !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }
  const response = await fetch('/api' + path, options);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(typeof data?.detail === 'string' ? data.detail : '요청을 처리할 수 없습니다. 잠시 뒤 다시 시도해 주세요.');
  }
  return data;
}

const dateFormatter = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', dateStyle: 'medium', timeStyle: 'short',
});

function formatDate(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : dateFormatter.format(date);
}

function route() {
  const hash = location.hash;
  return /^#\/news\/([0-9a-f]{24})$/.exec(hash)?.[1] ??
    /^#\/issue\/news-([0-9a-f]{24})-[0-9a-f]{12}(?:\/.*)?$/.exec(hash)?.[1];
}
const articleLink = id => '#/news/' + id;
const articleMeta = article => [article.category, article.source, formatDate(article.published_at)].filter(Boolean).join(' · ');

const topicImages = [
  ['homes', /부동산|아파트|주택|임대|전세|집값/],
  ['trade', /관세|수출|수입|무역|물류|환율/],
  ['power', /전력|에너지|원전|석유|천연가스|배터리/],
  ['chips', /반도체|칩|인공지능|데이터센터|삼성전자|하이닉스|엔비디아|젠슨 황|그래픽 카드|레이 트레이싱|아이폰|스마트폰|\b(?:GPU|RTX|GTX|DLSS|FSR)\b/i],
];

function articleImage({ title, description }) {
  const match = text => topicImages.find(([, pattern]) => pattern.test(text))?.[0];
  return match(title) ?? match(description || '') ?? 'seoul';
}

function ArticleImage({ article }) {
  return <img className="article-image" src={'/images/' + articleImage(article) + '.webp'} alt="" />;
}

function Feed({ feed }) {
  return <>
    <div className="feed-heading">
      <h1>오늘의 뉴스</h1>
      {feed.collected_at && <p className="meta">GNews · 마지막 수집 {formatDate(feed.collected_at)}</p>}
    </div>
    {feed.articles.length ? <div className="feed-grid">{feed.articles.map(article =>
      <article className="feed-card" key={article.id}>
        <ArticleImage article={article} />
        <div className="feed-copy">
        <p className="meta">{articleMeta(article)}</p>
        <h2><a href={articleLink(article.id)}>{article.title}</a></h2>
        {article.description && <p className="preview">{article.description}</p>}
        <a className="read-link" href={articleLink(article.id)}>기사 읽기와 AI 대화 <span aria-hidden="true">→</span></a>
        </div>
      </article>)}</div> : <p role="status">뉴스가 아직 준비되지 않았습니다.</p>}
  </>;
}

function App() {
  const [id, setId] = useState(route);
  const [feed, setFeed] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    function navigate() {
      setId(route());
      window.scrollTo(0, 0);
    }
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        setFeed(await request('/news', 'GET', undefined, controller.signal));
        setError('');
      } catch (failure) {
        if (controller.signal.aborted) return;
        setError(failure.message);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(refresh, 15000);
    }
    void refresh();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, []);
  const article = feed?.articles.find(item => item.id === id);
  return <>
    <header className="site-header"><div className="shell"><a href="#/">FINSCENARIO</a></div></header>
    <main className="shell">
      {error && <p role="alert" className="error">{error}</p>}
      {!feed ? <p role="status">뉴스를 불러오는 중입니다.</p>
        : !id ? <Feed feed={feed} />
        : article ? <ArticleDiscussion key={article.id} article={article} request={request} />
        : <><p>현재 편집판에서 이 기사를 찾을 수 없습니다.</p><a href="#/">뉴스 목록</a></>}
    </main>
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
