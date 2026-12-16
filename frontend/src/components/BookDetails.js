import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

const formatDate = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('ru-RU');
};

const formatDateTime = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

const formatDayShort = (isoDate) => {
  const parts = String(isoDate || '').split('-');
  return parts.length === 3 ? `${parts[2]}.${parts[1]}` : String(isoDate || '');
};

const formatDayFull = (isoDate) => {
  const parts = String(isoDate || '').split('-');
  return parts.length === 3
    ? `${parts[2]}.${parts[1]}.${parts[0]}`
    : String(isoDate || '');
};

const formatPercent = (value) => `${Math.round(Number(value) || 0)}%`;

function ProgressChart({ points }) {
  const safePoints = useMemo(
    () =>
      (points || []).map((point) => ({
        ...point,
        progress_percent: Math.max(
          0,
          Math.min(100, Number(point.progress_percent) || 0)
        ),
      })),
    [points]
  );

  if (!safePoints.length) {
    return <div className="text-muted">Пока нет данных о прогрессе чтения.</div>;
  }

  const width = 760;
  const height = 260;
  const left = 46;
  const right = 18;
  const top = 18;
  const bottom = 36;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;

  const xFor = (index) =>
    safePoints.length === 1
      ? left + plotWidth / 2
      : left + (index / (safePoints.length - 1)) * plotWidth;
  const yFor = (value) => top + (1 - value / 100) * plotHeight;

  const linePoints = safePoints
    .map((point, index) => `${xFor(index)},${yFor(point.progress_percent)}`)
    .join(' ');

  const areaPath =
    safePoints.length > 1
      ? `M ${xFor(0)},${yFor(0)} L ${safePoints
          .map((point, index) => `${xFor(index)},${yFor(point.progress_percent)}`)
          .join(' L ')} L ${xFor(safePoints.length - 1)},${yFor(0)} Z`
      : '';

  const labelIndices = [];
  const labelCount = Math.min(safePoints.length, 5);
  for (let k = 0; k < labelCount; k += 1) {
    const idx =
      labelCount === 1
        ? 0
        : Math.round((k * (safePoints.length - 1)) / (labelCount - 1));
    if (!labelIndices.includes(idx)) labelIndices.push(idx);
  }

  return (
    <div className="book-progress-chart">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="График прогресса чтения по датам"
        style={{ width: '100%', height: 'auto', display: 'block' }}
      >
        {[0, 25, 50, 75, 100].map((value) => (
          <g key={value}>
            <line
              x1={left}
              x2={width - right}
              y1={yFor(value)}
              y2={yFor(value)}
              stroke="rgba(255,255,255,0.12)"
              strokeDasharray="4 4"
            />
            <text
              x={left - 8}
              y={yFor(value) + 4}
              textAnchor="end"
              fontSize="11"
              fill="#adb5bd"
            >
              {value}%
            </text>
          </g>
        ))}
        {areaPath && (
          <path d={areaPath} fill="rgba(91, 141, 239, 0.18)" />
        )}
        {safePoints.length > 1 && (
          <polyline
            fill="none"
            stroke="#6fb7ff"
            strokeWidth="2.5"
            points={linePoints}
          />
        )}
        {safePoints.map((point, index) => {
          const prev = safePoints[index - 1];
          const next = safePoints[index + 1];
          const changed =
            !prev ||
            !next ||
            prev.progress_percent !== point.progress_percent ||
            next.progress_percent !== point.progress_percent;
          if (safePoints.length > 120 && !changed) return null;
          return (
            <circle
              key={point.date || index}
              cx={xFor(index)}
              cy={yFor(point.progress_percent)}
              r={safePoints.length <= 60 ? 3 : 2}
              fill="#6fb7ff"
            >
              <title>
                {`${formatDayFull(point.date)}: ${formatPercent(
                  point.progress_percent
                )}${
                  point.paragraph != null
                    ? ` · абзац ${point.paragraph}`
                    : ''
                }`}
              </title>
            </circle>
          );
        })}
        {labelIndices.map((idx) => (
          <text
            key={`x-${idx}`}
            x={xFor(idx)}
            y={height - 10}
            textAnchor={
              idx === 0
                ? 'start'
                : idx === safePoints.length - 1
                ? 'end'
                : 'middle'
            }
            fontSize="11"
            fill="#adb5bd"
          >
            {formatDayShort(safePoints[idx].date)}
          </text>
        ))}
      </svg>
    </div>
  );
}

function BookDetails() {
  const { id_book } = useParams();
  const navigate = useNavigate();
  const apiUrl = process.env.REACT_APP_API_URL;
  const [details, setDetails] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [busyAction, setBusyAction] = useState('');

  const loadDetails = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${apiUrl}/books/${id_book}`, {
        credentials: 'include',
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      setDetails(await res.json());
    } catch (err) {
      console.error('Failed to load book details', err);
      setError(err.message || 'Не удалось загрузить книгу.');
    } finally {
      setLoading(false);
    }
  }, [apiUrl, id_book]);

  useEffect(() => {
    loadDetails();
  }, [loadDetails]);

  const readFromStart = async () => {
    if (!details) return;
    setActionError('');
    setBusyAction('start');
    try {
      const startParagraph = details.min_paragraph ?? 1;
      const res = await fetch(`${apiUrl}/book/paragraph`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id_book: Number(id_book),
          id_new_paragraph: Number(startParagraph),
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      navigate(`/books/${id_book}/read`);
    } catch (err) {
      console.error('Failed to start from beginning', err);
      setActionError(err.message || 'Не удалось начать чтение с начала.');
    } finally {
      setBusyAction('');
    }
  };

  const renameBook = async () => {
    if (!details) return;
    const nextName = window.prompt('Новое название книги', details.book_name);
    if (nextName == null) return;
    const trimmed = nextName.trim();
    if (!trimmed) {
      setActionError('Название книги не может быть пустым.');
      return;
    }
    if (trimmed === details.book_name) return;

    setActionError('');
    setBusyAction('rename');
    try {
      const res = await fetch(`${apiUrl}/books/${id_book}`, {
        method: 'PATCH',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ book_name: trimmed }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setDetails((prev) =>
        prev ? { ...prev, book_name: data.book_name || trimmed } : prev
      );
    } catch (err) {
      console.error('Failed to rename book', err);
      setActionError(err.message || 'Не удалось переименовать книгу.');
    } finally {
      setBusyAction('');
    }
  };

  const resetProgress = async () => {
    if (!details) return;
    if (
      !window.confirm(
        `Сбросить прогресс книги «${details.book_name}»? Позиция чтения и история чтения будут удалены.`
      )
    ) {
      return;
    }
    setActionError('');
    setBusyAction('reset');
    try {
      const res = await fetch(`${apiUrl}/books/${id_book}/reset-progress`, {
        method: 'POST',
        credentials: 'include',
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      await loadDetails();
    } catch (err) {
      console.error('Failed to reset progress', err);
      setActionError(err.message || 'Не удалось сбросить прогресс.');
    } finally {
      setBusyAction('');
    }
  };

  const deleteBook = async () => {
    if (!details) return;
    if (
      !window.confirm(
        `Удалить книгу «${details.book_name}»? Это действие необратимо.`
      )
    ) {
      return;
    }
    setActionError('');
    setBusyAction('delete');
    try {
      const res = await fetch(`${apiUrl}/books/${id_book}`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      navigate('/books');
    } catch (err) {
      console.error('Failed to delete book', err);
      setActionError(err.message || 'Не удалось удалить книгу.');
    } finally {
      setBusyAction('');
    }
  };

  if (loading) {
    return (
      <div className="container mt-4 text-center">
        <div className="spinner-border text-primary" role="status">
          <span className="visually-hidden">Loading...</span>
        </div>
        <p className="mt-2">Загрузка книги...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="container mt-4 alert alert-danger">
        Ошибка: {error}
      </div>
    );
  }

  if (!details) {
    return (
      <div className="container mt-4 alert alert-info">
        Книга не найдена.
      </div>
    );
  }

  const progress = Math.max(
    0,
    Math.min(100, Number(details.progress_percent) || 0)
  );
  const busy = Boolean(busyAction);

  return (
    <div className="container mt-4">
      <div className="d-flex justify-content-between align-items-center mb-3">
        <h2 className="mb-0">{details.book_name}</h2>
        <Link to="/books" className="btn btn-outline-secondary">
          ← К списку книг
        </Link>
      </div>

      {actionError && (
        <div className="alert alert-danger" role="alert">
          {actionError}
        </div>
      )}

      <div className="d-flex flex-wrap gap-2 mb-4">
        <Link
          to={`/books/${id_book}/read`}
          className="btn btn-success"
        >
          Продолжить чтение
        </Link>
        <button
          type="button"
          className="btn btn-outline-primary"
          onClick={readFromStart}
          disabled={busy || details.min_paragraph == null}
        >
          {busyAction === 'start' ? 'Открываем…' : 'Читать с начала'}
        </button>
        <button
          type="button"
          className="btn btn-outline-secondary"
          onClick={renameBook}
          disabled={busy}
        >
          {busyAction === 'rename' ? 'Сохраняем…' : 'Переименовать'}
        </button>
        <button
          type="button"
          className="btn btn-outline-warning"
          onClick={resetProgress}
          disabled={busy}
        >
          {busyAction === 'reset' ? 'Сбрасываем…' : 'Сбросить прогресс'}
        </button>
        <button
          type="button"
          className="btn btn-outline-danger"
          onClick={deleteBook}
          disabled={busy}
        >
          {busyAction === 'delete' ? 'Удаляем…' : 'Удалить'}
        </button>
      </div>

      <div className="card mb-4">
        <div className="card-body">
          <h5 className="card-title">Информация о книге</h5>
          <div className="book-details-grid">
            <div>
              <span className="book-details-label">Название</span>
              <span>{details.book_name}</span>
            </div>
            <div>
              <span className="book-details-label">Дата добавления</span>
              <span>{formatDate(details.created_at)}</span>
            </div>
            <div>
              <span className="book-details-label">Последнее чтение</span>
              <span>{formatDateTime(details.last_read_at)}</span>
            </div>
            <div>
              <span className="book-details-label">Количество абзацев</span>
              <span>{details.total_paragraphs}</span>
            </div>
            <div>
              <span className="book-details-label">Количество предложений</span>
              <span>{details.sentence_count}</span>
            </div>
            <div>
              <span className="book-details-label">Текущая позиция</span>
              <span>
                {details.current_paragraph != null
                  ? `Абзац ${details.current_paragraph}`
                  : '—'}
              </span>
            </div>
            <div>
              <span className="book-details-label">Прогресс</span>
              <span>{formatPercent(progress)}</span>
            </div>
            <div>
              <span className="book-details-label">Прочитано за 24 часа</span>
              <span>{details.paragraphs_read_24h}</span>
            </div>
          </div>
          <div className="progress mt-3" style={{ height: '10px' }}>
            <div
              className="progress-bar bg-info"
              role="progressbar"
              style={{ width: `${progress}%` }}
              aria-valuenow={progress}
              aria-valuemin="0"
              aria-valuemax="100"
            />
          </div>
        </div>
      </div>

      <div className="card mb-4">
        <div className="card-body">
          <h5 className="card-title">Прогресс чтения по датам</h5>
          <p className="settings-hint mb-3">
            Динамика с даты начала чтения по сегодняшний день.
          </p>
          <ProgressChart points={details.progress_by_date} />
        </div>
      </div>
    </div>
  );
}

export default BookDetails;
