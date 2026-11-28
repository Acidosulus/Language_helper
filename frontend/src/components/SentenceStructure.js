import React from 'react';

/**
 * Отображение синтаксического разбора предложения.
 *
 * display:
 *  - off     — ничего не показываем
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
 */
function accentTags(group) {
  return (group.accent || '').split('+').filter(Boolean);
}

function accentClassName(group) {
  const tags = accentTags(group);
  if (!tags.length) return 'structure-mark-plain';
  return tags.map((tag) => `structure-accent-${tag}`).join(' ');
}

function SentenceStructure({ structure, display, chunks = false }) {
  if (!structure || !display || display === 'off') {
    return null;
  }

  // Неизвестный режим не должен ломать предложение: показываем подписи.
  const mode = [
    'colors',
    'emoji',
    'labels',
    'marks',
    'qtree',
    'tree',
    'table',
    'table_full',
  ].includes(display)
    ? display
    : 'labels';
  const inlineMode = ['colors', 'emoji', 'labels', 'marks'].includes(mode);

  const text = structure.sentence || '';
  const groups = structure.groups || [];
  const legend = structure.legend || [];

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
      let group = null;
      if (inlineMode) {
        group = groups.find((g) => (g.start ?? 0) <= left && left < (g.end ?? 0));
      }

      let node = piece;
      if (group) {
        if (mode === 'colors') {
          node = (
            <span
              className={`structure-role structure-role-${group.role}`}
              style={{ color: group.color }}
              title={group.label}
            >
              {piece}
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
              {piece}
            </>
          );
        } else if (mode === 'marks') {
          node = (
            <span
              className={`structure-mark ${accentClassName(group)}`}
              title={group.label}
            >
              {piece}
            </span>
          );
        } else {
          node = (
            <>
              {piece}
              {right === (group.end ?? 0) && (
                <sup className="structure-label">{group.short}</sup>
              )}
            </>
          );
        }
      }

      nodes.push(
        <React.Fragment key={`seg-${i}`}>
          {chunkStarts.has(left) && '['}
          {node}
          {chunkEnds.has(right) && ']'}
        </React.Fragment>
      );
    }
    return nodes;
  };

  return (
    <div className="structure-block">
      <p className="structure-sentence">{renderSegments()}</p>

      {/* Легенда нужна только для настоящих цветов; эмодзи и акценты
          пользователь расшифровывает сам. */}
      {mode === 'colors' && legend.length > 0 && (
        <p className="structure-legend">
          {legend.map((item) => (
            <span key={item.role} className="structure-legend-item">
              <span className="structure-emoji">{item.emoji}</span>{' '}
              {item.label}
            </span>
          ))}
        </p>
      )}

      {mode === 'qtree' && (
        <pre className="structure-tree">{structure.phrase_tree || '—'}</pre>
      )}

      {mode === 'tree' && (
        <pre className="structure-tree">{structure.tree || '—'}</pre>
      )}

      {mode === 'table' && (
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

      {mode === 'table_full' && (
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
