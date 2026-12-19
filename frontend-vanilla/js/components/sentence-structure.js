import { h, fragment } from '../core/dom.js';
import { ALL_MODES, INLINE_MODES, accentClassName, renderSegments } from './structure-utils.js';

function renderTree(structure) {
  const rows = structure.tree_rows;
  if (!Array.isArray(rows) || rows.length === 0) {
    return h('pre', { className: 'structure-tree' }, structure.tree || '—');
  }
  const frag = fragment();
  rows.forEach((segments, rowIndex) => {
    if (rowIndex > 0) frag.appendChild(document.createTextNode('\n'));
    segments.forEach((segment) => {
      if (segment.role) frag.appendChild(h('span', { style: { color: segment.color || undefined } }, segment.text));
      else frag.appendChild(document.createTextNode(segment.text));
    });
  });
  return h('pre', { className: 'structure-tree' }, frag);
}

function renderLegend(legend, inlineMode, mode) {
  if (!legend.length) return null;
  return h('p', { className: 'structure-legend' },
    legend.map((item) => {
      if (inlineMode && mode === 'marks') {
        return h('span', { className: 'structure-legend-item' },
          h('span', { className: `structure-mark ${accentClassName(item)}`, title: item.label }, item.label));
      }
      if (inlineMode && mode === 'colors') {
        return h('span', { className: 'structure-legend-item' },
          h('span', { style: { color: item.color } }, '●'), ' ', item.label);
      }
      return h('span', { className: 'structure-legend-item' },
        h('span', { className: 'structure-emoji' }, item.emoji), ' ', item.label);
    }),
  );
}

export function createSentenceStructure({ structure, display, chunks = false, view = 'all', sparkleWords = false, studyMap = null }) {
  if (!structure || !display) return null;
  const mode = ALL_MODES.includes(display) ? display : 'labels';
  const inlineMode = INLINE_MODES.includes(mode);
  if (mode === 'off' && !chunks && view !== 'analysis') return null;

  const groups = structure.groups || [];
  const legend = structure.legend || [];
  const segOpts = { mode, chunks, sparkleWords, studyMap, inlineMode };

  if (view === 'inline') return renderSegments(structure, segOpts);

  const showText = view !== 'analysis';
  const showAnalysis = view !== 'text' && view !== 'inline';
  const showLegend = inlineMode && (view === 'analysis' || mode === 'colors');

  const children = [];
  if (showText) {
    children.push(h('p', { className: 'structure-sentence' }, renderSegments(structure, segOpts)));
  }
  if (showAnalysis && showLegend) children.push(renderLegend(legend, inlineMode, mode));
  if (showAnalysis && mode === 'qtree') {
    children.push(h('pre', { className: 'structure-tree' }, structure.phrase_tree || '—'));
  }
  if (showAnalysis && mode === 'tree') children.push(renderTree(structure));
  if (showAnalysis && mode === 'table') {
    children.push(h('table', { className: 'structure-table' },
      h('thead', null, h('tr', null, h('th', null, 'Роль'), h('th', null, 'Текст'))),
      h('tbody', null, groups.map((group) => h('tr', null, h('td', null, group.label), h('td', null, group.text)))),
    ));
  }
  if (showAnalysis && mode === 'table_full') {
    children.push(h('table', { className: 'structure-table' },
      h('thead', null, h('tr', null, h('th', null, 'Слово'), h('th', null, 'Роль'), h('th', null, 'Вопрос'), h('th', null, 'Перевод'))),
      h('tbody', null, (structure.phrases || []).map((item) => h('tr', null,
        h('td', null, item.text),
        h('td', null, item.role_label),
        h('td', null, item.question),
        h('td', null, item.translation || ''),
      ))),
    ));
  }
  return h('div', { className: 'structure-block' }, children);
}
