import React from 'react';

/**
 * Отображение синтаксического разбора предложения.
 *
 * display:
 *  - off     — без разбора (но скобки смысловых групп при chunks)
 *  - colors  — настоящие цвета (браузер)
 *  - emoji   — цветные метки перед фрагментами
 *  - labels  — надстрочные подписи ролей
 *  - marks   — акценты без цвета (фон/подчёркивание/курсив)
 *  - qtree   — упрощённое дерево с вопросами
 *  - tree    — дерево зависимостей
 *  - table   — таблица «роль → текст»
 *  - table_full — таблица «слово/роль/вопрос/перевод»
 *
 * chunks — независимая опция: смысловые группы рисуются квадратными
 * скобками прямо в предложении, вместе с разметкой ролей. Дубля строки нет.
 *
 * view:
 *  - 'all'      — предложение + пояснения (по умолчанию, превью настроек);
 *  - 'inline'   — только предложение в строку (для ридера);
 *  - 'text'     — только предложение отдельным абзацем;
 *  - 'analysis' — только пояснения (дерево/таблица/легенда) для попапа.
 */
function accentTags(group) {
  return (group.accent || '').split('+').filter(Boolean);
}

function accentClassName(group) {
  const tags = accentTags(group);
  if (!tags.length) return 'structure-mark-plain';
  return tags.map((tag) => `structure-accent-${tag}`).join(' ');
}

const INLINE_MODES = ['colors', 'emoji', 'labels', 'marks'];
const ALL_MODES = [
  'off',
  'colors',
  'emoji',
  'labels',
  'marks',
  'qtree',
  'tree',
  'table',
  'table_full',
];

function SentenceStructure({
  structure,
  display,
  chunks = false,
  view = 'all',
  sparkleWords = false,
  studyMap = null,
}) {
  if (!structure || !display) return null;
  const mode = ALL_MODES.includes(display) ? display : 'labels';
  const inlineMode = INLINE_MODES.includes(mode);
  if (mode === 'off' && !chunks && view !== 'analysis') return null;

  const text = structure.sentence || '';
  const groups = structure.groups || [];
  const legend = structure.legend || [];

  const wrapWords = (value) => {
    if (!sparkleWords && !studyMap) return value;
    return value.split(/(\s+)/).map((part, index) => {
      if (!/\S/.test(part)) {
        return <React.Fragment key={`s-${index}`}>{part}</React.Fragment>;
      }
      const info = studyMap ? studyMap[part.toLowerCase()] : null;
      if (!info) {
        return sparkleWords ? (
          <span key={`w-${index}`} className="reading-word">
            {part}
          </span>
        ) : (
          <React.Fragment key={`w-${index}`}>{part}</React.Fragment>
        );
      }
      const title = [
        info.translations || '',
        info.transcription ? ` [${info.transcription}]` : '',
      ]
        .join('')
        .trim();
      return (
        <span
          key={`w-${index}`}
          className={sparkleWords ? 'reading-word study-word' : 'study-word'}
          title={title || undefined}
          style={{ color: '#fff3cd' }}
        >
          {part}
        </span>
      );
    });
  };

  const renderSegments = () => {
    const rawSpans =
      chunks && Array.isArray(structure.chunk_spans)
        ? structure.chunk_spans
        : [];
    const spans = rawSpans
      .filter((span) => (span.end ?? 0) > (span.start ?? 0))
      .map((span) => [span.start ?? 0, span.end ?? 0])
      .sort((a, b) => a[0] - b[0]);

    const boundaries = new Set([0, text.length]);
    groups.forEach((group) => {
      boundaries.add(group.start ?? 0);
      boundaries.add(group.end ?? 0);
    });
    spans.forEach(([start, end]) => {
      boundaries.add(start);
      boundaries.add(end);
    });
    const points = [...boundaries]
      .filter((point) => point >= 0 && point <= text.length)
      .sort((a, b) => a - b);
    const chunkStarts = new Set(spans.map(([start]) => start));
    const chunkEnds = new Set(spans.map(([, end]) => end));

    const nodes = [];
    for (let i = 0; i < points.length - 1; i += 1) {
      const left = points[i];
      const right = points[i + 1];
      if (right <= left) continue;
      const piece = text.slice(left, right);
      const content = wrapWords(piece);
      let group = null;
      if (inlineMode) {
        group = groups.find((g) => (g.start ?? 0) <= left && left < (g.end ?? 0));
      }

      let node = content;
      if (group) {
        if (mode === 'colors') {
          node = (
            <span
              className={`structure-role structure-role-${group.role}`}
              style={{ color: group.color }}
              title={group.label}
            >
              {content}
            </span>
          );
        } else if (mode === 'emoji') {
          node = (
            <>
              {left === (group.start ?? 0) && (
                <>
                  <span className="structure-emoji" title={group.label}>
                    {group.emoji}
                  </span>{' '}
                </>
              )}
              {content}
            </>
          );
        } else if (mode === 'marks') {
          node = (
            <span
              className={`structure-mark ${accentClassName(group)}`}
              title={group.label}
            >
              {content}
            </span>
          );
        } else {
          node = (
            <>
              {content}
              {right === (group.end ?? 0) && (
                <sup className="structure-label">{group.short}</sup>
              )}
            </>
          );
        }
      }

      nodes.push(
        <React.Fragment key={`seg-${i}`}>
          {chunkStarts.has(left) && (
            <span className="structure-bracket">[</span>
          )}
          {node}
          {chunkEnds.has(right) && (
            <span className="structure-bracket">]</span>
          )}
        </React.Fragment>
      );
    }
    return nodes;
  };

  const renderTree = () => {
    const rows = structure.tree_rows;
    if (!Array.isArray(rows) || rows.length === 0) {
      return <pre className="structure-tree">{structure.tree || '—'}</pre>;
    }
    return (
      <pre className="structure-tree">
        {rows.map((segments, rowIndex) => (
          <React.Fragment key={`tree-row-${rowIndex}`}>
            {rowIndex > 0 && '\n'}
            {segments.map((segment, segIndex) =>
              segment.role ? (
                <span
                  key={`tree-seg-${rowIndex}-${segIndex}`}
                  style={{ color: segment.color || undefined }}
                >
                  {segment.text}
                </span>
              ) : (
                <React.Fragment key={`tree-seg-${rowIndex}-${segIndex}`}>
                  {segment.text}
                </React.Fragment>
              ),
            )}
          </React.Fragment>
        ))}
      </pre>
    );
  };

  const renderLegend = () => {
    if (!legend.length) return null;
    return (
      <p className="structure-legend">
        {legend.map((item) => {
          if (inlineMode && mode === 'marks') {
            return (
              <span key={item.role} className="structure-legend-item">
                <span
                  className={`structure-mark ${accentClassName(item)}`}
                  title={item.label}
                >
                  {item.label}
                </span>
              </span>
            );
          }
          if (inlineMode && mode === 'colors') {
            return (
              <span key={item.role} className="structure-legend-item">
                <span style={{ color: item.color }}>●</span> {item.label}
              </span>
            );
          }
          return (
            <span key={item.role} className="structure-legend-item">
              <span className="structure-emoji">{item.emoji}</span> {item.label}
            </span>
          );
        })}
      </p>
    );
  };

  if (view === 'inline') {
    return <>{renderSegments()}</>;
  }

  const showText = view !== 'analysis';
  const showAnalysis = view !== 'text' && view !== 'inline';
  const showLegend =
    inlineMode && (view === 'analysis' || mode === 'colors');

  return (
    <div className="structure-block">
      {showText && (
        <p className="structure-sentence">{renderSegments()}</p>
      )}

      {showAnalysis && showLegend && renderLegend()}

      {showAnalysis && mode === 'qtree' && (
        <pre className="structure-tree">{structure.phrase_tree || '—'}</pre>
      )}

      {showAnalysis && mode === 'tree' && renderTree()}

      {showAnalysis && mode === 'table' && (
        <table className="structure-table">
          <thead>
            <tr>
              <th>Роль</th>
              <th>Текст</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((group, index) => (
              <tr key={`row-${index}`}>
                <td>{group.label}</td>
                <td>{group.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {showAnalysis && mode === 'table_full' && (
        <table className="structure-table">
          <thead>
            <tr>
              <th>Слово</th>
              <th>Роль</th>
              <th>Вопрос</th>
              <th>Перевод</th>
            </tr>
          </thead>
          <tbody>
            {(structure.phrases || []).map((item, index) => (
              <tr key={`phrase-${index}`}>
                <td>{item.text}</td>
                <td>{item.role_label}</td>
                <td>{item.question}</td>
                <td>{item.translation || ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default SentenceStructure;
