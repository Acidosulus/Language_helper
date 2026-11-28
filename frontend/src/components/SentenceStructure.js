import React from 'react';

/**
 * Отображение синтаксического разбора предложения.
 *
 * display:
 *  - off     — ничего не показываем
 *  - colors  — настоящие цвета (браузер)
 *  - emoji   — цветные метки перед фрагментами
 *  - labels  — надстрочные подписи ролей
 *  - tree    — дерево зависимостей
 *  - table   — таблица «роль → текст»
 */
function SentenceStructure({ structure, display }) {
  if (!structure || !display || display === 'off') {
    return null;
  }

  const text = structure.sentence || '';
  const groups = structure.groups || [];
  const legend = structure.legend || [];

  const renderInline = () => {
    if (!groups.length) return text;
    const parts = [];
    let position = 0;
    groups.forEach((group, index) => {
      const start = group.start ?? 0;
      const end = group.end ?? 0;
      if (start < position || end <= start) return;
      if (start > position) {
        parts.push(
          <React.Fragment key={`gap-${index}`}>
            {text.slice(position, start)}
          </React.Fragment>
        );
      }
      const chunk = text.slice(start, end);
      if (display === 'colors') {
        parts.push(
          <span
            key={`group-${index}`}
            className={`structure-role structure-role-${group.role}`}
            style={{ color: group.color }}
            title={group.label}
          >
            {chunk}
          </span>
        );
      } else if (display === 'emoji') {
        parts.push(
          <React.Fragment key={`group-${index}`}>
            <span className="structure-emoji" title={group.label}>
              {group.emoji}
            </span>{' '}
            {chunk}
          </React.Fragment>
        );
      } else {
        parts.push(
          <React.Fragment key={`group-${index}`}>
            {chunk}
            <sup className="structure-label">{group.short}</sup>
          </React.Fragment>
        );
      }
      position = end;
    });
    if (position < text.length) {
      parts.push(
        <React.Fragment key="tail">{text.slice(position)}</React.Fragment>
      );
    }
    return parts;
  };

  return (
    <div className="structure-block">
      {(display === 'colors' ||
        display === 'emoji' ||
        display === 'labels') && (
        <p className="structure-sentence">{renderInline()}</p>
      )}

      {(display === 'colors' || display === 'emoji') && legend.length > 0 && (
        <p className="structure-legend">
          {legend.map((item) => (
            <span key={item.role} className="structure-legend-item">
              <span className="structure-emoji">{item.emoji}</span> {item.label}
            </span>
          ))}
        </p>
      )}

      {display === 'tree' && (
        <>
          <p className="structure-sentence">{text}</p>
          <pre className="structure-tree">{structure.tree || '—'}</pre>
        </>
      )}

      {display === 'table' && (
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
    </div>
  );
}

export default SentenceStructure;
