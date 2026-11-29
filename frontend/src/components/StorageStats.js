import React, { useCallback, useEffect, useState } from 'react';

function formatNumber(value) {
  return Number(value || 0).toLocaleString('ru-RU');
}

const STORAGE_PALETTE = [
  '#5b8def',
  '#43a047',
  '#e0b400',
  '#a35de8',
  '#e05555',
  '#26a69a',
  '#ff8a65',
  '#7986cb',
  '#8d6e63',
  '#4dd0e1',
  '#dce775',
  '#ba68c8',
  '#90a4ae',
  '#f06292',
  '#aed581',
];

function colorFor(index) {
  return STORAGE_PALETTE[index % STORAGE_PALETTE.length];
}

function formatBytes(bytes) {
  const value = Number(bytes || 0);
  if (value <= 0) return '0 Б';
  const units = ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ'];
  let index = 0;
  let size = value;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return `${size.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function StorageStats({ apiUrl }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${apiUrl}/account/storage`, {
        credentials: 'include',
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData(await res.json());
    } catch (e) {
      console.error('Failed to load storage stats', e);
      setError('Не удалось загрузить статистику хранилища.');
    } finally {
      setLoading(false);
    }
  }, [apiUrl]);

  useEffect(() => {
    load();
  }, [load]);

  const total = Math.max(1, data?.total_bytes || 0);
  const items = (data?.items || []).filter((item) => item.bytes > 0);

  return (
    <div className="storage-stats">
      <p className="settings-hint">
        Приблизительный объём данных пользователя в БД (по размеру строк, без
        индексов и служебных структур).
      </p>

      {loading && <p className="settings-hint">Загрузка…</p>}
      {error && <div className="error">{error}</div>}

      {!loading && data && (
        <>
          <div className="usage-cards">
            <div className="usage-card">
              <div className="usage-card-value">{formatBytes(data.total_bytes)}</div>
              <div className="usage-card-label">всего</div>
            </div>
            <div className="usage-card">
              <div className="usage-card-value">
                {formatNumber(data.total_rows)}
              </div>
              <div className="usage-card-label">записей</div>
            </div>
          </div>

          {items.length === 0 && (
            <p className="settings-hint">Данных пока нет.</p>
          )}

          {items.length > 0 && (
            <>
              <div className="table-responsive">
                <table className="table table-sm usage-table">
                  <thead>
                    <tr>
                      <th>Объект</th>
                      <th>Записей</th>
                      <th>Размер</th>
                      <th>Доля</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item, index) => (
                      <tr key={item.category}>
                        <td>
                          <span
                            className="usage-dot"
                            style={{ background: colorFor(index) }}
                          />
                          {item.category}
                        </td>
                        <td>{formatNumber(item.rows)}</td>
                        <td>{formatBytes(item.bytes)}</td>
                        <td>{((item.bytes / total) * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h4 className="settings-subtitle">Распределение</h4>
              <div className="usage-chart">
                {items.map((item, index) => (
                  <div className="usage-chart-row" key={item.category}>
                    <span className="usage-chart-date">{item.category}</span>
                    <div className="usage-chart-bar">
                      <div
                        className="usage-chart-fill"
                        style={{
                          width: `${Math.max(1, (item.bytes / total) * 100)}%`,
                          background: colorFor(index),
                        }}
                        title={`${formatBytes(item.bytes)}`}
                      />
                    </div>
                    <span className="usage-chart-value">
                      {formatBytes(item.bytes)}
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

export default StorageStats;
