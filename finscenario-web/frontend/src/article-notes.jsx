import { useCallback, useEffect, useState } from 'react';

const PREFIX = 'finscenario.article-notes.v1.';
const AUTO_KEY = `${PREFIX}auto`;
const NOTE_LIMIT = 1500;
const QUOTE_LIMIT = 12000;

function readNotes(key) {
  const value = JSON.parse(localStorage.getItem(key) || '[]');
  return Array.isArray(value) ? value.filter(note =>
    note && typeof note.id === 'string' && typeof note.quote === 'string' && typeof note.text === 'string') : [];
}

export function useArticleNotes(id) {
  const key = `${PREFIX}${id}`;
  const [notes, setNotes] = useState(() => {
    try { return readNotes(key); } catch { return []; }
  });
  const [automatic, setAutomatic] = useState(() => {
    try { return localStorage.getItem(AUTO_KEY) === 'true'; } catch { return false; }
  });
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    function sync(event) {
      try {
        if (event.key === key || event.key === null) setNotes(readNotes(key));
        if (event.key === AUTO_KEY || event.key === null) setAutomatic(localStorage.getItem(AUTO_KEY) === 'true');
      } catch {
        setFeedback({ error: true, text: '이 브라우저에서 저장된 메모를 읽을 수 없습니다.' });
      }
    }
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, [key]);

  const changeNotes = useCallback((change, text) => {
    try {
      const current = readNotes(key);
      const updated = change(current);
      if (updated === current) {
        setFeedback({ text: '이미 저장한 문장입니다.' });
        return false;
      }
      localStorage.setItem(key, JSON.stringify(updated));
      setNotes(updated);
      setFeedback({ text });
      return true;
    } catch {
      setFeedback({ error: true, text: '메모를 저장할 수 없습니다. 브라우저 저장 공간을 확인해 주세요.' });
      return false;
    }
  }, [key]);

  function toggleAutomatic(value) {
    try {
      localStorage.setItem(AUTO_KEY, String(value));
      setAutomatic(value);
      setFeedback(null);
    } catch {
      setFeedback({ error: true, text: '이 브라우저에서 자동 저장 설정을 저장할 수 없습니다.' });
    }
  }

  const addQuote = useCallback(value => {
    const quote = value.trim();
    if (!quote) return;
    if (quote.length > QUOTE_LIMIT) {
      setFeedback({ error: true, text: '선택한 본문을 나눠 저장해 주세요. 한 번에 최대 12,000자까지 저장합니다.' });
      return;
    }
    changeNotes(current => {
      const normalized = quote.replace(/\s+/g, ' ');
      if (current.some(note => note.quote.replace(/\s+/g, ' ') === normalized)) return current;
      return [{ id: crypto.randomUUID(), quote, text: '' }, ...current];
    }, '선택한 문장을 메모에 저장했습니다.');
  }, [changeNotes]);

  function writeNote(value) {
    const text = value.trim();
    return text && changeNotes(current => [{ id: crypto.randomUUID(), quote: '', text }, ...current], '메모를 저장했습니다.');
  }

  function removeNote(noteId) {
    changeNotes(current => current.filter(note => note.id !== noteId), '메모를 삭제했습니다.');
  }

  return { notes, automatic, feedback, toggleAutomatic, addQuote, writeNote, removeNote };
}

function downloadNotes(article, notes) {
  const title = article.title || '기사';
  const filenameTitle = Array.from(title.replace(/[<>:"/\\|?*\u0000-\u001f]/g, ' ').replace(/\s+/g, ' ').trim())
    .slice(0, 60).join('').replace(/[. ]+$/, '') || '기사';
  const header = [title, article.source && `출처: ${article.source}`, article.url && `원문: ${article.url}`]
    .filter(Boolean).join('\n');
  const entries = notes.map((note, index) => [
    `${index + 1}. ${note.quote ? '본문 인용' : '내 메모'}`, note.quote, note.text,
  ].filter(Boolean).join('\n'));
  const content = [header, ...entries].join('\n\n').replace(/\r\n|\r|\n/g, '\r\n') + '\r\n';
  const url = URL.createObjectURL(new Blob(['\ufeff', content], { type: 'text/plain;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `Ask me 메모 - ${filenameTitle}.txt`;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ArticleNotes({ article, memo, selection }) {
  const [draft, setDraft] = useState('');
  return <section className="reader-notes" aria-labelledby="reader-notes-title">
    <div className="notes-heading">
      <h2 id="reader-notes-title" tabIndex={-1}>내 메모</h2>
      <button type="button" className="secondary" disabled={!memo.notes.length}
        onClick={() => downloadNotes(article, memo.notes)}>메모 파일로 저장</button>
    </div>
    <label className="notes-toggle">
      <input type="checkbox" checked={memo.automatic} onChange={event => memo.toggleAutomatic(event.target.checked)} />
      본문 드래그 자동 저장
    </label>
    <p className="meta">내 메모를 열어 둔 상태에서 본문을 마우스로 드래그해 저장할 수 있습니다. 메모는 이 브라우저에 저장됩니다.</p>
    {!memo.automatic && selection && <button type="button" className="secondary" onMouseDown={event => event.preventDefault()}
      onClick={() => memo.addQuote(selection)}>선택한 문장 저장</button>}
    {memo.feedback && <p role={memo.feedback.error ? 'alert' : 'status'}
      className={memo.feedback.error ? 'notice error' : 'meta'}>{memo.feedback.text}</p>}
    {memo.notes.length ? <ol className="notes-list" aria-label="이 기사에서 저장한 메모">
      {memo.notes.map(note => <li key={note.id}>
        {note.quote && <blockquote>{note.quote}</blockquote>}
        {note.text && <p>{note.text}</p>}
        <button type="button" className="quiet" onClick={() => memo.removeNote(note.id)}>삭제</button>
      </li>)}
    </ol> : <p className="empty">이 기사에서 저장한 메모가 없습니다.</p>}
    <form className="notes-form" onSubmit={event => {
      event.preventDefault();
      if (memo.writeNote(draft)) setDraft('');
    }}>
      <label>직접 메모하기
        <textarea value={draft} onChange={event => setDraft(event.target.value)} rows={2}
          maxLength={NOTE_LIMIT} placeholder="기억하고 싶은 생각을 적어 보세요." />
      </label>
      <button type="submit" className="primary" disabled={!draft.trim()}>메모 저장</button>
    </form>
  </section>;
}
