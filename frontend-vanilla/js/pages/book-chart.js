import { h } from '../core/dom.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

function svg(tag, attrs, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== null && v !== undefined) el.setAttribute(k, String(v));
    }
  }
  for (const child of children) {
    if (child == null) continue;
    if (child instanceof Node) el.appendChild(child);
    else el.appendChild(document.createTextNode(String(child)));
  }
  return el;
}

function formatDayShort(isoDate) {
  const parts = String(isoDate || '').split('-');
  return parts.length === 3 ? `${parts[2]}.${parts[1]}` : String(isoDate || '');
}

function formatDayFull(isoDate) {
  const parts = String(isoDate || '').split('-');
  return parts.length === 3 ? `${parts[2]}.${parts[1]}.${parts[0]}` : String(isoDate || '');
}

export function buildProgressChart(points) {
  const safePoints = (points || []).map((point) => ({
    ...point,
    progress_percent: Math.max(0, Math.min(100, Number(point.progress_percent) || 0)),
  }));
  if (!safePoints.length) {
    return h('div', { className: 'text-muted' }, 'Пока нет данных о прогрессе чтения.');
  }

  const width = 760, height = 260, left = 46, right = 18, top = 18, bottom = 36;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const xFor = (index) => (safePoints.length === 1 ? left + plotWidth / 2 : left + (index / (safePoints.length - 1)) * plotWidth);
  const yFor = (value) => top + (1 - value / 100) * plotHeight;
  const linePoints = safePoints.map((p, i) => `${xFor(i)},${yFor(p.progress_percent)}`).join(' ');
  const areaPath = safePoints.length > 1
    ? `M ${xFor(0)},${yFor(0)} L ${safePoints.map((p, i) => `${xFor(i)},${yFor(p.progress_percent)}`).join(' L ')} L ${xFor(safePoints.length - 1)},${yFor(0)} Z`
    : '';

  const labelIndices = [];
  const labelCount = Math.min(safePoints.length, 5);
  for (let k = 0; k < labelCount; k += 1) {
    const idx = labelCount === 1 ? 0 : Math.round((k * (safePoints.length - 1)) / (labelCount - 1));
    if (!labelIndices.includes(idx)) labelIndices.push(idx);
  }

  const svgEl = svg('svg', {
    viewBox: `0 0 ${width} ${height}`,
    role: 'img',
    'aria-label': 'График прогресса чтения по датам',
    style: 'width: 100%; height: auto; display: block',
  });

  for (const value of [0, 25, 50, 75, 100]) {
    svgEl.appendChild(svg('g', null,
      svg('line', { x1: left, x2: width - right, y1: yFor(value), y2: yFor(value), stroke: 'rgba(255,255,255,0.12)', 'stroke-dasharray': '4 4' }),
      svg('text', { x: left - 8, y: yFor(value) + 4, 'text-anchor': 'end', 'font-size': '11', fill: '#adb5bd' }, `${value}%`),
    ));
  }
  if (areaPath) svgEl.appendChild(svg('path', { d: areaPath, fill: 'rgba(91, 141, 239, 0.18)' }));
  if (safePoints.length > 1) svgEl.appendChild(svg('polyline', { fill: 'none', stroke: '#6fb7ff', 'stroke-width': '2.5', points: linePoints }));

  safePoints.forEach((point, index) => {
    const prev = safePoints[index - 1];
    const next = safePoints[index + 1];
    const changed = !prev || !next || prev.progress_percent !== point.progress_percent || next.progress_percent !== point.progress_percent;
    if (safePoints.length > 120 && !changed) return;
    const title = `${formatDayFull(point.date)}: ${Math.round(point.progress_percent)}%${point.paragraph != null ? ` · абзац ${point.paragraph}` : ''}`;
    svgEl.appendChild(svg('circle', {
      cx: xFor(index), cy: yFor(point.progress_percent),
      r: safePoints.length <= 60 ? 3 : 2, fill: '#6fb7ff',
    }, svg('title', null, title)));
  });

  labelIndices.forEach((idx) => {
    svgEl.appendChild(svg('text', {
      x: xFor(idx), y: height - 10,
      'text-anchor': idx === 0 ? 'start' : idx === safePoints.length - 1 ? 'end' : 'middle',
      'font-size': '11', fill: '#adb5bd',
    }, formatDayShort(safePoints[idx].date)));
  });

  return h('div', { className: 'book-progress-chart' }, svgEl);
}
