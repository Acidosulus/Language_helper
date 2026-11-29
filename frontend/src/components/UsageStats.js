import React, { useCallback, useEffect, useMemo, useState } from 'react';

function formatNumber(value) {
  return Number(value || 0).toLocaleString('ru-RU');
}

function formatDuration(ms) {
  const value = Number(ms || 0);
  if (value <= 0) return '0';
  if (value < 1000) return `${formatNumber(value)} мс`;
  const seconds = value / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)} с`;
  const minutes = seconds / 60;
  if (minutes < 60) return `${minutes.toFixed(1)} мин`;
  return `${(minutes / 60).toFixed(1)} ч`;
}

const KIND_COLORS = {
  structure: '#5b8def',
  translation: '#43a047',
  phrase_translation: '#e0b400',
  explanation: '#a35de8',
};

function UsageStats({ apiUrl }) {
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${apiUrl}/account/usage?days=${days}`, {
        credentials: 'include',
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(await res.json());
    } catch (e) {
      console.error('Failed to load usage stats', e);
      setError('Не удалось загрузить статистику.');
    } finally {
      setLoading(false);
    }
  }, [apiUrl, days]);

  useEffect(() => {
    load();
  }, [load]);

  const daily = useMemo(() => {
    const map = new Map();
    (data?.daily || []).forEach((row) => {
      const key = row.date || '—';
      if (!map.has(key)) {
        map.set(key, { date: key, duration_ms: 0, total_tokens: 0, count: 0 });
      }
      const item = map.get(key);
      item.duration_ms += row.duration_ms || 0;
      item.total_tokens += row.total_tokens || 0;
      item.count += row.count || 0;
    });
    return [...map.values()].sort((a, b) => (a.date < b.date ? -1 : 1));
  }, [data]);

  const maxDaily = Math.max(1, ...daily.map((item) => item.duration_ms));
  const overall = data?.overall || {};

  return (
    <div className="usage-stats">
      <div className="usage-toolbar">
        <span>Период:</span>
        {[7, 30, 90].map((value) => (
          <button
            key={value}
            type="button"
            className={`nav-button small ${days === value ? '' : 'secondary'}`}
            onClick={() => setDays(value)}
          >
            {value} дн.
          </button>
        ))}
        {loading && <span className="settings-hint">Загрузка…</span>}
      </div>

      {error && <div className="error">{error}</div>}

      {!loading && data && (
        <>
          <div className="usage-cards">
            <div className="usage-card">
              <div className="usage-card-value">{formatNumber(overall.count)}</div>
              <div className="usage-card-label">операций</div>
            </div>
            <div className="usage-card">
              <div className="usage-card-value">
                {formatDuration(overall.duration_ms)}
              </div>
              <div className="usage-card-label">время</div>
            </div>
            <div className="usage-card">
              <div className="usage-card-value">
                {formatNumber(overall.total_tokens)}
              </div>
              <div className="usage-card-label">токенов</div>
            </div>
          </div>

          {overall.count === 0 && (
            <p className="settings-hint">
              За выбранный период операций не зафиксировано.
            </p>
          )}

          {overall.count > 0 && (
            <>
              <h4 className="settings-subtitle">По типу операции</h4>
              <div className="table-responsive">
                <table className="table table-sm usage-table">
                  <thead>
                    <tr>
                      <th>Операция</th>
                      <th>Кол-во</th>
                      <th>Время</th>
                      <th>Вход</th>
                      <th>Выход</th>
                      <th>Рассуждение</th>
                      <th>Всего токенов</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data.by_kind || []).map((row) => (
                      <tr key={row.kind}>
                        <td>
                          <span
                            className="usage-dot"
                            style={{
                              background: KIND_COLORS[row.kind] || '#888',
                            }}
                          />
                          {row.label}
                        </td>
                        <td>{formatNumber(row.count)}</td>
                        <td>{formatDuration(row.duration_ms)}</td>
                        <td>{formatNumber(row.input_tokens)}</td>
                        <td>{formatNumber(row.output_tokens)}</td>
                        <td>{formatNumber(row.reasoning_tokens)}</td>
                        <td>{formatNumber(row.total_tokens)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h4 className="settings-subtitle">По модели</h4>
              <div className="table-responsive">
                <table className="table table-sm usage-table">
                  <thead>
                    <tr>
                      <th>Операция</th>
                      <th>Провайдер</th>
                      <th>Модель</th>
                      <th>Кол-во</th>
                      <th>Время</th>
                      <th>Токены</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data.by_model || []).map((row, index) => (
                      <tr key={`${row.kind}-${row.model}-${index}`}>
                        <td>
                          <span
                            className="usage-dot"
                            style={{
                              background: KIND_COLORS[row.kind] || '#888',
                            }}
                          />
                          {row.label}
                        </td>
                        <td>{row.provider || '—'}</td>
                        <td>{row.model || '—'}</td>
                        <td>{formatNumber(row.count)}</td>
                        <td>{formatDuration(row.duration_ms)}</td>
                        <td>{formatNumber(row.total_tokens)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h4 className="settings-subtitle">По дням (время)</h4>
              <div className="usage-chart">
                {daily.map((item) => (
                  <div className="usage-chart-row" key={item.date}>
                    <span className="usage-chart-date">{item.date}</span>
                    <div className="usage-chart-bar">
                      <div
                        className="usage-chart-fill"
                        style={{
                          width: `${Math.max(2, (item.duration_ms / maxDaily) * 100)}%`,
                        }}
                        title={`${formatDuration(item.duration_ms)} · ${formatNumber(
                          item.total_tokens,
                        )} токенов`}
                      />
                    </div>
                    <span className="usage-chart-value">
                      {formatDuration(item.duration_ms)}
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}

export default UsageStats;
