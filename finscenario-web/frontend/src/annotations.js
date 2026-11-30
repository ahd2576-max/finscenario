export function numberParagraphs(summary, blocks) {
  const texts = [summary];
  function number(blocks) {
    return blocks.map(block => {
      if (block.kind === 'list') return { ...block, items: block.items.map(number) };
      const paragraph = texts.length;
      texts.push(block.text);
      return { ...block, paragraph };
    });
  }
  return { texts, blocks: number(blocks) };
}

function nearestOffset(text, quote, preferred) {
  let best = -1;
  for (let offset = text.indexOf(quote); offset >= 0; offset = text.indexOf(quote, offset + 1)) {
    if (best < 0 || Math.abs(offset - preferred) < Math.abs(best - preferred)) best = offset;
  }
  return best;
}

export function locateHighlight(highlight, texts) {
  const { paragraph, start_offset, end_offset, quote } = highlight;
  const text = texts[paragraph];
  if (text?.slice(start_offset, end_offset) === quote) return { paragraph, start: start_offset, end: end_offset };
  const order = [paragraph, ...texts.map((_, index) => index)
    .filter(index => index !== paragraph && (index > 0 || paragraph === 0))
    .sort((left, right) => Math.abs(left - paragraph) - Math.abs(right - paragraph))];
  for (const index of order) {
    const start = nearestOffset(texts[index] || '', quote, start_offset);
    if (start >= 0) return { paragraph: index, start, end: start + quote.length };
  }
  return null;
}

export function paragraphPieces(text, highlights) {
  const boundaries = [...new Set([0, text.length, ...highlights.flatMap(({ location }) => [location.start, location.end])])]
    .sort((left, right) => left - right);
  return boundaries.slice(0, -1).map((start, index) => {
    const end = boundaries[index + 1];
    const mark = highlights.filter(({ location }) => location.start <= start && location.end >= end)
      .sort((left, right) => right.updated_at.localeCompare(left.updated_at))[0];
    return { start, text: text.slice(start, end), mark };
  });
}

export function selectionInArticle(selection) {
  if (!selection || selection.isCollapsed || selection.rangeCount !== 1) return null;
  const range = selection.getRangeAt(0);
  const paragraphAt = node => (node.nodeType === 1 ? node : node.parentElement)?.closest('[data-annotation-paragraph]');
  const first = paragraphAt(range.startContainer);
  const last = paragraphAt(range.endContainer);
  const article = first?.closest('.article-detail');
  if (!article || !last || !article.contains(last)) return null;

  function offset(paragraph, node, position) {
    const before = range.cloneRange();
    before.selectNodeContents(paragraph);
    before.setEnd(node, position);
    return before.toString().length;
  }
  const anchors = [];
  for (const paragraph of article.querySelectorAll('[data-annotation-paragraph]')) {
    if (!range.intersectsNode(paragraph)) continue;
    const text = paragraph.textContent;
    const from = paragraph === first ? offset(paragraph, range.startContainer, range.startOffset) : 0;
    const to = paragraph === last ? offset(paragraph, range.endContainer, range.endOffset) : text.length;
    const selected = text.slice(from, to);
    const quote = selected.trim();
    if (!quote) continue;
    const start = from + selected.length - selected.trimStart().length;
    anchors.push({ paragraph: Number(paragraph.dataset.annotationParagraph), start_offset: start, end_offset: start + quote.length, quote });
  }
  const quote = anchors.map(anchor => anchor.quote).join(' ');
  if (!quote || quote.length > 4000 || anchors.length > 50) return null;
  const rect = range.getBoundingClientRect();
  if (!rect.width && !rect.height) return null;
  return { anchors, quote, rect };
}
