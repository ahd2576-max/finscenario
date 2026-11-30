import React from 'react';
import { paragraphPieces } from './annotations.js';

function MarkedText({ text, paragraph, marks, flash, onMark, as: Element = 'p' }) {
  const highlights = marks.get(paragraph) || [];
  return <Element data-annotation-paragraph={paragraph} className={flash?.paragraph === paragraph ? 'paragraph-flash' : undefined}>
    {paragraphPieces(text, highlights).map(piece => piece.mark
      ? <mark key={piece.start} className={piece.mark.color + (flash?.id === piece.mark.id ? ' mark-flash' : '')}
          data-highlight-id={piece.mark.id}
          role="button" tabIndex={0} aria-label={'하이라이트 편집: ' + piece.text}
          onClick={() => { if (window.getSelection()?.isCollapsed !== false) onMark(piece.mark); }}
          onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              onMark(piece.mark);
            }
          }}>{piece.text}</mark>
      : <React.Fragment key={piece.start}>{piece.text}</React.Fragment>)}
  </Element>;
}

function Paragraphs({ blocks, marking }) {
  return blocks.map((block, index) => {
    if (block.kind === 'list') {
      const List = block.ordered ? 'ol' : 'ul';
      const start = Number.parseInt(block.start, 10);
      return <List key={index} start={block.ordered && Number.isSafeInteger(start) ? start : undefined}>
        {block.items.map((item, itemIndex) => <li key={itemIndex}><Paragraphs blocks={item} marking={marking} /></li>)}
      </List>;
    }
    return <MarkedText key={block.paragraph} as={block.kind === 'heading' ? 'h3' : 'p'}
      text={block.text} paragraph={block.paragraph} {...marking} />;
  });
}

export function ArticleReading({ article, detail, error, reading, marking }) {
  const current = detail ?? article;
  const url = /^https?:\/\//i.test(current.url || '') ? current.url : '';

  return <article className="article-detail">
    <h1>{current.title}</h1>
    <section className="article-summary" aria-labelledby="article-summary-title">
      <h2 id="article-summary-title">기사 요약</h2>
      {reading.texts[0] ? <MarkedText text={reading.texts[0]} paragraph={0} {...marking} />
        : <p>제공된 기사 요약이 없습니다.</p>}
    </section>
    <section className="article-body" aria-labelledby="article-body-title">
      <h2 id="article-body-title">기사 원문</h2>
      {error ? <p role="alert" className="error">{error}</p>
        : !detail || detail.extraction_status === 'pending' ? <p role="status" className="meta">본문을 준비하고 있습니다.</p>
        : detail.extraction_status !== 'success' || !detail.paragraphs.length
          ? <p>이 기사의 전체 본문은 원문 사이트에서 확인할 수 있습니다.</p>
          : <div className="article-text"><Paragraphs blocks={reading.blocks} marking={marking} /></div>}
      {(current.source || url) && <footer className="article-source">
        {current.source && <span className="meta">출처 {current.source}</span>}
        {url && <a href={url} target="_blank" rel="noreferrer">원문 사이트에서 보기</a>}
      </footer>}
    </section>
  </article>;
}
