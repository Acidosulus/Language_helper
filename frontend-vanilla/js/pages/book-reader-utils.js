import { h, fragment } from '../core/dom.js';

const ENGLISH_RUN = /[A-Za-z][A-Za-z'’-]*(?:\s+[A-Za-z][A-Za-z'’-]*)*/g;

export function wrapWordsForGlow(text) {
  if (!text) return document.createTextNode(text || '');
  const frag = fragment();
  text.split(/(\s+)/).forEach((part) => {
    if (/\S/.test(part)) frag.appendChild(h('span', { className: 'reading-word' }, part));
    else frag.appendChild(document.createTextNode(part));
  });
  return frag;
}

const escapeRegex = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function renderSentenceText(text, studyMap, opts = {}) {
  const glow = !!opts.glow;
  if (!text) return document.createTextNode('');
  const words = Object.keys(studyMap || {});
  if (!words.length && !glow) return document.createTextNode(text);

  const patterns = words.sort((a, b) => b.length - a.length).map((w) => escapeRegex(w));
  const re = patterns.length ? new RegExp(`(${patterns.join('|')})`, 'gi') : null;
  const out = fragment();
  const pushPlain = (slice) => {
    if (!slice) return;
    if (glow) out.appendChild(wrapWordsForGlow(slice));
    else out.appendChild(document.createTextNode(slice));
  };
  let lastIndex = 0;
  let m;
  while (re && (m = re.exec(text)) !== null) {
    const start = m.index;
    const end = start + m[0].length;
    if (start > lastIndex) pushPlain(text.slice(lastIndex, start));
    const raw = m[0];
    const key = String(raw).toLowerCase();
    const info = studyMap[key] || studyMap[String(m[1] || '').toLowerCase()];
    const title = [info?.translations || '', info?.transcription ? ` [${info.transcription}]` : ''].join('').trim();
    out.appendChild(h('span', {
      className: glow ? 'study-word reading-word' : 'study-word',
      title: title || undefined,
      style: { color: '#fff3cd' },
    }, raw));
    lastIndex = end;
  }
  if (lastIndex < text.length) pushPlain(text.slice(lastIndex));
  return out;
}

export function getStudyWordsForText(text, studyMap) {
  if (!text || !studyMap) return [];
  const tokens = String(text).toLowerCase().match(/[\p{L}\p{N}_'-]+/gu) || [];
  const seen = new Set();
  const found = [];
  tokens.forEach((token) => {
    if (seen.has(token)) return;
    const info = studyMap[token];
    if (info) { seen.add(token); found.push(info); }
  });
  return found;
}

export function getStudyWordsForParagraph(paragraph, studyMap) {
  if (!paragraph || !studyMap) return [];
  const text = (paragraph.sentences || []).map((s) => s.sentence || '').join(' ');
  return getStudyWordsForText(text, studyMap);
}

export function coloredSegments(value) {
  if (!value) return document.createTextNode(value || '');
  const frag = fragment();
  let last = 0;
  const re = new RegExp(ENGLISH_RUN.source, 'g');
  let match;
  while ((match = re.exec(value)) !== null) {
    if (match.index > last) frag.appendChild(h('span', { className: 'llm-ru' }, value.slice(last, match.index)));
    frag.appendChild(h('span', { className: 'llm-en' }, match[0]));
    last = match.index + match[0].length;
  }
  if (last < value.length) frag.appendChild(h('span', { className: 'llm-ru' }, value.slice(last)));
  return frag;
}

export function renderExplanation(value) {
  const lines = String(value || '').split(/\r?\n/);
  const out = [];
  let bullets = [];
  const flushBullets = () => {
    if (bullets.length) {
      out.push(h('ul', { className: 'llm-bullets' }, bullets));
      bullets = [];
    }
  };
  lines.forEach((raw) => {
    let line = raw.trim();
    if (!line) return;
    line = line.replace(/^#{1,6}\s*/, '').replace(/^\*\*(.+)\*\*$/, '$1').replace(/^__(.+)__$/, '$1');
    const bullet = line.match(/^(?:[-•*]|\d+[.)])\s+(.*)$/);
    if (bullet) {
      const content = bullet[1];
      const colon = content.indexOf(':');
      let label = null;
      let rest = content;
      if (colon > 0 && colon <= 60) {
        label = content.slice(0, colon + 1);
        rest = content.slice(colon + 1);
      }
      bullets.push(h('li', { className: 'llm-bullet' },
        label ? h('strong', { className: 'llm-bullet-label' }, coloredSegments(label)) : null,
        coloredSegments(rest),
      ));
      return;
    }
    flushBullets();
    if (line.endsWith(':') && line.length <= 80) {
      out.push(h('div', { className: 'llm-heading-line' }, line));
      return;
    }
    out.push(h('p', { className: 'llm-paragraph' }, coloredSegments(line)));
  });
  flushBullets();
  return out;
}
