import { h, fragment } from '../core/dom.js';

export const INLINE_MODES = ['colors', 'emoji', 'labels', 'marks'];
export const ALL_MODES = ['off', 'colors', 'emoji', 'labels', 'marks', 'qtree', 'tree', 'table', 'table_full'];

export function accentTags(group) {
  return (group.accent || '').split('+').filter(Boolean);
}

export function accentClassName(group) {
  const tags = accentTags(group);
  if (!tags.length) return 'structure-mark-plain';
  return tags.map((tag) => `structure-accent-${tag}`).join(' ');
}

export function wrapWords(value, sparkleWords, studyMap) {
  if (!sparkleWords && !studyMap) return document.createTextNode(value);
  const frag = fragment();
  value.split(/(\s+)/).forEach((part) => {
    if (!/\S/.test(part)) {
      frag.appendChild(document.createTextNode(part));
      return;
    }
    const info = studyMap ? studyMap[part.toLowerCase()] : null;
    if (!info) {
      if (sparkleWords) frag.appendChild(h('span', { className: 'reading-word' }, part));
      else frag.appendChild(document.createTextNode(part));
      return;
    }
    const title = [info.translations || '', info.transcription ? ` [${info.transcription}]` : ''].join('').trim();
    frag.appendChild(h('span', {
      className: sparkleWords ? 'reading-word study-word' : 'study-word',
      title: title || undefined,
      style: { color: '#fff3cd' },
    }, part));
  });
  return frag;
}

export function renderSegments(structure, { mode, chunks, sparkleWords, studyMap, inlineMode }) {
  const text = structure.sentence || '';
  const groups = structure.groups || [];
  const rawSpans = chunks && Array.isArray(structure.chunk_spans) ? structure.chunk_spans : [];
  const spans = rawSpans
    .filter((span) => (span.end ?? 0) > (span.start ?? 0))
    .map((span) => [span.start ?? 0, span.end ?? 0])
    .sort((a, b) => a[0] - b[0]);

  const boundaries = new Set([0, text.length]);
  groups.forEach((g) => { boundaries.add(g.start ?? 0); boundaries.add(g.end ?? 0); });
  spans.forEach(([start, end]) => { boundaries.add(start); boundaries.add(end); });
  const points = [...boundaries].filter((p) => p >= 0 && p <= text.length).sort((a, b) => a - b);
  const chunkStarts = new Set(spans.map(([start]) => start));
  const chunkEnds = new Set(spans.map(([, end]) => end));

  const out = fragment();
  for (let i = 0; i < points.length - 1; i += 1) {
    const left = points[i];
    const right = points[i + 1];
    if (right <= left) continue;
    const piece = text.slice(left, right);
    const content = wrapWords(piece, sparkleWords, studyMap);
    let group = null;
    if (inlineMode) group = groups.find((g) => (g.start ?? 0) <= left && left < (g.end ?? 0));

    let node = content;
    if (group) {
      if (mode === 'colors') {
        node = h('span', { className: `structure-role structure-role-${group.role}`, style: { color: group.color }, title: group.label }, content);
      } else if (mode === 'emoji') {
        node = fragment(
          left === (group.start ?? 0) ? fragment(h('span', { className: 'structure-emoji', title: group.label }, group.emoji), document.createTextNode(' ')) : null,
          content,
        );
      } else if (mode === 'marks') {
        node = h('span', { className: `structure-mark ${accentClassName(group)}`, title: group.label }, content);
      } else {
        node = fragment(
          content,
          right === (group.end ?? 0) ? h('sup', { className: 'structure-label' }, group.short) : null,
        );
      }
    }

    if (chunkStarts.has(left)) out.appendChild(h('span', { className: 'structure-bracket' }, '['));
    out.appendChild(node);
    if (chunkEnds.has(right)) out.appendChild(h('span', { className: 'structure-bracket' }, ']'));
  }
  return out;
}
