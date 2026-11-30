import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArticleReading } from './article-reading.jsx';
import { locateHighlight, numberParagraphs, selectionInArticle } from './annotations.js';

const EMPTY = { highlights: [], keywords: [] };
const MAX_QUESTION = 4200;

function savedTurns(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    return Array.isArray(value) ? value.filter(item =>
      typeof item?.question === 'string' && typeof item?.answer === 'string') : [];
  } catch {
    return [];
  }
}

function SelectionToolbar({ selection, onColor, onMemo, onAsk, disabled }) {
  const { rect } = selection;
  const width = Math.min(330, window.innerWidth - 16);
  const left = Math.max(width / 2 + 8, Math.min(rect.left + rect.width / 2, window.innerWidth - width / 2 - 8));
  const above = rect.top > 62;
  const top = Math.min(window.innerHeight - (above ? 8 : 55), above ? rect.top - 8 : rect.bottom + 8);
  return <div className="selection-toolbar" role="toolbar" aria-label="선택한 구절"
    style={{ left, top, width }} data-above={above} onMouseDown={event => event.preventDefault()}>
    <button type="button" className="swatch yellow" aria-label="노란색 하이라이트" title="노란색 하이라이트"
      disabled={disabled} onClick={() => onColor('yellow')} />
    <button type="button" className="swatch green" aria-label="초록색 하이라이트" title="초록색 하이라이트"
      disabled={disabled} onClick={() => onColor('green')} />
    <button type="button" onClick={onMemo} disabled={disabled}>메모</button>
    <button type="button" onClick={onAsk}>AI에게 물어보기</button>
  </div>;
}

function MemoEditor({ item, busy, error, onSave, onRemove, onClose }) {
  const dialog = useRef(null);
  const [memo, setMemo] = useState(item.memo || '');
  const [color, setColor] = useState(item.color || 'yellow');
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);
  return <dialog ref={dialog} className="memo-dialog" aria-labelledby="memo-title"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <h2 id="memo-title">{item.id ? '하이라이트·메모' : '메모 추가'}</h2>
    <blockquote>{item.quote}</blockquote>
    <form onSubmit={event => { event.preventDefault(); onSave(color, memo); }}>
      <fieldset className="memo-colors">
        <legend>하이라이트 색</legend>
        <label><input type="radio" name="highlight-color" checked={color === 'yellow'}
          onChange={() => setColor('yellow')} /> 노랑</label>
        <label><input type="radio" name="highlight-color" checked={color === 'green'}
          onChange={() => setColor('green')} /> 초록</label>
      </fieldset>
      <label htmlFor="memo-text">메모</label>
      <textarea id="memo-text" value={memo} maxLength={2000} rows={4} autoFocus
        onChange={event => setMemo(event.target.value)} />
      {error && <p role="alert" className="error">{error}</p>}
      <div className="memo-actions">
        <button type="submit" disabled={busy}>저장</button>
        <button type="button" className="quiet-button" disabled={busy} onClick={onClose}>닫기</button>
        {item.id && item.memo && <button type="button" className="quiet-button" disabled={busy}
          onClick={() => onSave(color, '')}>메모 삭제</button>}
        {item.id && <button type="button" className="quiet-button danger-button" disabled={busy}
          onClick={onRemove}>{item.memo ? '하이라이트와 메모 삭제' : '하이라이트 삭제'}</button>}
      </div>
    </form>
  </dialog>;
}

function MemoList({ highlights, keywords, loading, onJump, onEdit }) {
  return <div id="memo-panel" role="tabpanel" aria-labelledby="memo-tab" className="memo-list">
    {loading && <p role="status" className="meta">학습 기록을 불러오는 중입니다.</p>}
    {!loading && !highlights.length && <p className="meta">저장한 하이라이트와 메모가 없습니다.</p>}
    <ul className="saved-memos">
      {highlights.map(item => <li key={item.id} className={'saved-memo ' + item.color}>
        <button type="button" className="memo-quote" onClick={() => item.location ? onJump(item) : onEdit(item)}>
          {item.quote}
        </button>
        {!item.location && <p className="meta">원문 위치를 찾을 수 없음</p>}
        {item.location && item.partial && <p className="meta">일부 구절의 원문 위치를 찾을 수 없음</p>}
        {item.memo && <p className="saved-memo-text">{item.memo}</p>}
        <button type="button" className="quiet-button memo-edit" onClick={() => onEdit(item)}>편집</button>
      </li>)}
    </ul>
    <h3>이 기사에서 알아본 키워드</h3>
    {keywords.length ? <ul className="keyword-list">{keywords.map(keyword => <li key={keyword}>{keyword}</li>)}</ul>
      : <p className="meta">아직 알아본 키워드가 없습니다.</p>}
  </div>;
}

function ChatPanel({ articleId, base, request, initial, draft, setDraft, inputRef, active, onKeyword, canRecord }) {
  const storageKey = 'finscenario:chat:' + articleId;
  const [turns, setTurns] = useState(() => savedTurns(storageKey));
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const sending = useRef(false);
  const conversation = useRef(null);
  const recommendation = turns.at(-1)?.recommendation ?? initial;

  useEffect(() => {
    const scroller = conversation.current;
    if (active && scroller) scroller.scrollTop = scroller.scrollHeight;
  }, [turns, pending, active]);

  async function send(question, keyword) {
    const text = question.trim();
    if (!text || sending.current) return;
    sending.current = true;
    setPending(text);
    setError('');
    if (keyword) onKeyword(keyword);
    try {
      const { answer, follow_up_questions, keywords } = await request(base + '/chat', 'POST', {
        question: text,
        history: turns.slice(-6).map(turn => ({ question: turn.question, answer: turn.answer })),
        asked_questions: turns.slice(-40).map(turn => turn.question),
      });
      const updated = [...turns, { question: text, answer, recommendation: { follow_up_questions, keywords } }].slice(-40);
      setTurns(updated);
      setDraft(current => current.trim() === text ? '' : current);
      try {
        localStorage.setItem(storageKey, JSON.stringify(updated));
      } catch {
        // Keep the conversation in memory when browser storage is unavailable.
      }
    } catch (failure) {
      setError(failure.message);
    } finally {
      sending.current = false;
      setPending('');
    }
  }

  return <div id="chat-panel" role="tabpanel" aria-labelledby="chat-tab" hidden={!active} className="chat-panel">
    <div ref={conversation} role="log" aria-label="대화 기록" className="conversation" tabIndex={0}>
      {!turns.length && !pending && <p className="meta conversation-intro">이 기사에서 궁금한 점을 물어보세요.</p>}
      {turns.map(({ question, answer }, index) => <div className="turn" key={index}>
        <div className="message user"><strong>나</strong><p>{question}</p></div>
        <div className="message assistant"><strong>AI</strong><p>{answer}</p></div>
      </div>)}
      {pending && <div className="turn">
        <div className="message user"><strong>나</strong><p>{pending}</p></div>
        <p role="status" className="meta">AI가 답변을 작성하고 있습니다.</p>
      </div>}
    </div>
    <div className="chat-composer">
      {error && <p role="alert" className="error">{error}</p>}
      <form onSubmit={event => { event.preventDefault(); void send(draft); }}>
        <label htmlFor="question" className="visually-hidden">질문</label>
        <textarea id="question" ref={inputRef} value={draft} maxLength={MAX_QUESTION} rows={2}
          onChange={event => setDraft(event.target.value)} placeholder="이 기사에 대해 질문하기" />
        <button type="submit" disabled={!!pending || !draft.trim()}>전송</button>
      </form>
      {recommendation.follow_up_questions?.length > 0 && <div className="suggestion-row">
        <span className="meta">추천 질문</span>
        {recommendation.follow_up_questions.map(question => <button type="button" title={question}
          key={question} disabled={!!pending} onClick={() => void send(question)}>{question}</button>)}
      </div>}
      {recommendation.keywords?.length > 0 && <div className="suggestion-row keyword-chips">
        <span className="meta">관련 키워드</span>
        {recommendation.keywords.map(keyword => <button type="button" key={keyword}
          disabled={!!pending || !canRecord} onClick={() => void send(`[${keyword}]가 뭐야?`, keyword)}>{keyword}</button>)}
      </div>}
    </div>
  </div>;
}

export function ArticleDiscussion({ article, request }) {
  const base = '/news/' + article.id;
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState('');
  const [learning, setLearning] = useState(null);
  const [learningError, setLearningError] = useState('');
  const [learningRetry, retryLearning] = useState(0);
  const [initial, setInitial] = useState({});
  const [tab, setTab] = useState('chat');
  const [open, setOpen] = useState(false);
  const [mobile, setMobile] = useState(() => window.matchMedia('(max-width: 900px)').matches);
  const [draft, setDraft] = useState('');
  const [focus, setFocus] = useState(0);
  const [selection, setSelection] = useState(null);
  const [editor, setEditor] = useState(null);
  const [editorError, setEditorError] = useState('');
  const [saving, setSaving] = useState(false);
  const [flash, setFlash] = useState(null);
  const page = useRef(null);
  const input = useRef(null);
  const trigger = useRef(null);
  const close = useRef(null);
  const flashTimer = useRef(null);
  const writes = useRef(Promise.resolve());
  const reading = useMemo(() => numberParagraphs(detail?.summary ?? article.description, detail?.paragraphs || []),
    [detail, article.description]);
  const highlights = useMemo(() => (learning?.highlights || []).map(item => ({ ...item, location: locateHighlight(item, reading.texts) }))
    .sort((a, b) => (a.location?.paragraph ?? Infinity) - (b.location?.paragraph ?? Infinity) ||
      (a.location?.start ?? a.start_offset) - (b.location?.start ?? b.start_offset)), [learning, reading]);
  const marks = useMemo(() => {
    const byParagraph = new Map();
    for (const highlight of highlights) {
      if (!highlight.location) continue;
      const paragraph = highlight.location.paragraph;
      if (!byParagraph.has(paragraph)) byParagraph.set(paragraph, []);
      byParagraph.get(paragraph).push(highlight);
    }
    return byParagraph;
  }, [highlights]);
  const memoGroups = useMemo(() => {
    const grouped = new Map();
    for (const item of highlights) {
      const key = item.group_id || item.id;
      if (!grouped.has(key)) grouped.set(key, []);
      grouped.get(key).push(item);
    }
    return Array.from(grouped.values(), items => ({
      ...items[0], partial: items.some(item => !item.location),
      quote: [...items].sort((a, b) => a.paragraph - b.paragraph || a.start_offset - b.start_offset)
        .map(item => item.quote).join(' '),
    }));
  }, [highlights]);

  useEffect(() => {
    const controller = new AbortController();
    request(base, 'GET', undefined, controller.signal).then(result => {
      if (!controller.signal.aborted) {
        setDetail(result);
        setDetailError('');
      }
    }).catch(error => {
      if (!controller.signal.aborted) setDetailError(error.message);
    });
    return () => controller.abort();
  }, [base, article.reading_revision, request]);

  useEffect(() => {
    const controller = new AbortController();
    request(base + '/learning', 'GET', undefined, controller.signal).then(result => {
      if (!controller.signal.aborted) {
        setLearning(result);
        setLearningError('');
      }
    }).catch(error => {
      if (!controller.signal.aborted) setLearningError(error.message);
    });
    return () => controller.abort();
  }, [base, request, learningRetry]);

  useEffect(() => {
    if (!detail || detail.extraction_status === 'pending') return;
    const controller = new AbortController();
    let timer;
    function load() {
      request(base + '/recommendations', 'GET', undefined, controller.signal).then(result => {
        if (controller.signal.aborted) return;
        if (result.pending) timer = window.setTimeout(load, 900);
        else setInitial(result);
      }).catch(() => {
        if (!controller.signal.aborted) setInitial({});
      });
    }
    load();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [base, detail, request]);

  useEffect(() => {
    let frame;
    function capture() {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = undefined;
        const next = selectionInArticle(window.getSelection());
        setSelection(next && next.rect.bottom > 0 && next.rect.top < window.innerHeight ? next : null);
      });
    }
    document.addEventListener('selectionchange', capture);
    window.addEventListener('scroll', capture);
    window.addEventListener('resize', capture);
    return () => {
      document.removeEventListener('selectionchange', capture);
      window.removeEventListener('scroll', capture);
      window.removeEventListener('resize', capture);
      cancelAnimationFrame(frame);
      window.clearTimeout(flashTimer.current);
    };
  }, []);

  useEffect(() => {
    if (!focus || tab !== 'chat') return;
    const frame = requestAnimationFrame(() => input.current?.focus({ preventScroll: true }));
    return () => cancelAnimationFrame(frame);
  }, [focus, tab]);

  useEffect(() => {
    const query = window.matchMedia('(max-width: 900px)');
    const changed = event => setMobile(event.matches);
    query.addEventListener('change', changed);
    return () => query.removeEventListener('change', changed);
  }, []);

  useEffect(() => {
    if (!open || !mobile) return;
    function escape(event) {
      if (event.key === 'Escape' && !editor) {
        setOpen(false);
        trigger.current?.focus({ preventScroll: true });
      }
    }
    // Keep the article stable while interacting with the bottom sheet.
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', escape);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener('keydown', escape);
    };
  }, [open, mobile, editor]);

  function write(path, method, payload) {
    const operation = writes.current.then(() => request(base + path, method, payload));
    writes.current = operation.catch(() => {});
    return operation.then(result => {
      setLearning(result);
      setLearningError('');
    });
  }

  function clearSelection() {
    window.getSelection()?.removeAllRanges();
    setSelection(null);
  }

  async function saveHighlight(path, method, payload) {
    setSaving(true);
    setEditorError('');
    try {
      await write(path, method, payload);
      setEditor(null);
    } catch (error) {
      if (editor) setEditorError(error.message);
      else setLearningError(error.message);
    } finally {
      setSaving(false);
    }
  }

  function addColor(color) {
    const ranges = selection.anchors;
    clearSelection();
    void saveHighlight('/highlights', 'POST', { ranges, color });
  }

  function edit(item) {
    clearSelection();
    setEditorError('');
    setEditor(item.id ? memoGroups.find(group => (group.group_id || group.id) === (item.group_id || item.id)) || item : item);
  }

  function askSelection() {
    const { quote } = selection;
    clearSelection();
    setDraft(`'${quote}'이 무슨 뜻이야?`);
    setTab('chat');
    setOpen(true);
    setFocus(value => value + 1);
  }

  function jump(item) {
    const { paragraph } = item.location;
    const mark = page.current?.querySelector(`[data-highlight-id="${item.id}"]`);
    const element = mark || page.current?.querySelector(`[data-annotation-paragraph="${paragraph}"]`);
    setOpen(false);
    window.clearTimeout(flashTimer.current);
    setFlash({ paragraph, id: item.id });
    requestAnimationFrame(() => element?.scrollIntoView({ behavior: 'smooth', block: 'center' }));
    flashTimer.current = window.setTimeout(() => setFlash(null), 1800);
  }

  function toggleSheet() {
    setOpen(true);
    if (tab === 'chat') setFocus(value => value + 1);
    else requestAnimationFrame(() => close.current?.focus({ preventScroll: true }));
  }

  function dismissSheet() {
    setOpen(false);
    trigger.current?.focus({ preventScroll: true });
  }

  const learningData = learning || EMPTY;
  return <>
    <a className="back-link" href="#/">← 뉴스 목록</a>
    <div className="discussion-layout">
      <div className="reading-column" ref={page}>
        <ArticleReading article={article} detail={detail} error={detailError} reading={reading}
          marking={{ marks, flash, onMark: edit }} />
      </div>
      <button ref={trigger} type="button" className="sheet-launch" onClick={toggleSheet} aria-controls="discussion-panel"
        aria-expanded={open}>질문하기</button>
      {open && <button type="button" className="sheet-backdrop" aria-label="패널 닫기" tabIndex={-1} onClick={dismissSheet} />}
      <aside className="discussion-panel" id="discussion-panel" aria-label="기사 챗봇과 내 메모" data-open={open}
        role={open && mobile ? 'dialog' : undefined} aria-modal={open && mobile ? true : undefined}>
        <div className="discussion-panel-header">
          <div role="tablist" aria-label="기사 학습 도구">
            <button id="chat-tab" role="tab" type="button" aria-selected={tab === 'chat'} aria-controls="chat-panel"
              onClick={() => setTab('chat')}>챗봇</button>
            <button id="memo-tab" role="tab" type="button" aria-selected={tab === 'memo'} aria-controls="memo-panel"
              onClick={() => setTab('memo')}>내 메모</button>
          </div>
          <button ref={close} type="button" className="sheet-close quiet-button" onClick={dismissSheet}>닫기</button>
        </div>
        {learningError && <div className="learning-error" role="alert">{learningError}
          {!learning && <button type="button" className="quiet-button" onClick={() => retryLearning(value => value + 1)}>다시 불러오기</button>}
        </div>}
        <ChatPanel articleId={article.id} base={base} request={request} initial={initial} draft={draft} setDraft={setDraft}
          inputRef={input} active={tab === 'chat'} canRecord={!!learning}
          onKeyword={keyword => void write('/keywords', 'POST', { keyword }).catch(error => setLearningError(error.message))} />
        {tab === 'memo' && <MemoList highlights={memoGroups} keywords={learningData.keywords}
          loading={!learning && !learningError} onJump={jump} onEdit={edit} />}
      </aside>
    </div>
    {selection && !editor && <SelectionToolbar selection={selection} disabled={!learning || saving}
      onColor={addColor} onMemo={() => edit({ ranges: selection.anchors, quote: selection.quote })} onAsk={askSelection} />}
    {editor && <MemoEditor item={editor} busy={saving} error={editorError} onClose={() => setEditor(null)}
      onSave={(color, memo) => {
        if (editor.id) void saveHighlight('/highlights/' + editor.id, 'PATCH', { color, memo });
        else void saveHighlight('/highlights', 'POST', { ranges: editor.ranges, color, memo });
      }}
      onRemove={() => void saveHighlight('/highlights/' + editor.id, 'DELETE')} />}
  </>;
}
