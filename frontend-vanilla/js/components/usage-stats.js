import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';

const KIND_COLORS = {
  structure: '#5b8def',
  translation: '#43a047',
  phrase_translation: '#e0b400',
  explanation: '#a35de8',
};

function formatNumber(value) { return Number(value || 0).toLocaleString('ru-RU'); }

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

export function createUsageStats() {
  const state = { days: 30, data: null, loading: true, error: '' };
  const host = h('div', { className: 'usage-stats' });

  async function load() {
    state.loading = true; state.error = ''; render();
    try {
      const res = await apiFetch(`/account/usage?days=${state.days}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.data = await res.json();
    } catch (e) {
      console.error('Failed to load usage stats', e);
      state.error = 'Не удалось загрузить статистику.';
    } finally {
      state.loading = false; render();
    }
  }

  function render() {
    const data = state.data;
    const dailyMap = new Map();
    (data?.daily || []).forEach((row) => {
      const key = row.date || '—';
      if (!dailyMap.has(key)) dailyMap.set(key, { date: key, duration_ms: 0, total_tokens: 0, count: 0 });
      const item = dailyMap.get(key);
      item.duration_ms += row.duration_ms || 0;
      item.total_tokens += row.total_tokens || 0;
      item.count += row.count || 0;
    });
    const daily = [...dailyMap.values()].sort((a, b) => (a.date < b.date ? -1 : 1));
    const maxDaily = Math.max(1, ...daily.map((item) => item.duration_ms));
    const overall = data?.overall || {};

    const children = [
      h('div', { className: 'usage-toolbar' },
        h('span', null, 'Период:'),
        [7, 30, 90].map((value) => h('button', {
          type: 'button',
          className: `nav-button small ${state.days === value ? '' : 'secondary'}`,
          onclick: () => { state.days = value; load(); },
        }, `${value} дн.`)),
        state.loading ? h('span', { className: 'settings-hint' }, 'Загрузка…') : null,
      ),
      state.error ? h('div', { className: 'error' }, state.error) : null,
    ];

    if (!state.loading && data) {
      children.push(h('div', { className: 'usage-cards' },
        h('div', { className: 'usage-card' }, h('div', { className: 'usage-card-value' }, formatNumber(overall.count)), h('div', { className: 'usage-card-label' }, 'операций')),
        h('div', { className: 'usage-card' }, h('div', { className: 'usage-card-value' }, formatDuration(overall.duration_ms)), h('div', { className: 'usage-card-label' }, 'время')),
        h('div', { className: 'usage-card' }, h('div', { className: 'usage-card-value' }, formatNumber(overall.total_tokens)), h('div', { className: 'usage-card-label' }, 'токенов')),
      ));
      if (overall.count === 0) {
        children.push(h('p', { className: 'settings-hint' }, 'За выбранный период операций не зафиксировано.'));
      } else {
        const table = (headers, rows) => h('div', { className: 'table-responsive' },
          h('table', { className: 'table table-sm usage-table' },
            h('thead', null, h('tr', null, headers.map((t) => h('th', null, t)))),
            h('tbody', null, rows),
          ),
        );
        const dot = (kind) => h('span', { className: 'usage-dot', style: { background: KIND_COLORS[kind] || '#888' } });
        children.push(
          h('h4', { className: 'settings-subtitle' }, 'По типу операции'),
          table(['Операция', 'Кол-во', 'Время', 'Вход', 'Выход', 'Рассуждение', 'Всего токенов'],
            (data.by_kind || []).map((row) => h('tr', null,
              h('td', null, dot(row.kind), row.label),
              h('td', null, formatNumber(row.count)),
              h('td', null, formatDuration(row.duration_ms)),
              h('td', null, formatNumber(row.input_tokens)),
              h('td', null, formatNumber(row.output_tokens)),
              h('td', null, formatNumber(row.reasoning_tokens)),
              h('td', null, formatNumber(row.total_tokens)),
            ))),
          h('h4', { className: 'settings-subtitle' }, 'По модели'),
          table(['Операция', 'Провайдер', 'Модель', 'Кол-во', 'Время', 'Токены'],
            (data.by_model || []).map((row) => h('tr', null,
              h('td', null, dot(row.kind), row.label),
              h('td', null, row.provider || '—'),
              h('td', null, row.model || '—'),
              h('td', null, formatNumber(row.count)),
              h('td', null, formatDuration(row.duration_ms)),
              h('td', null, formatNumber(row.total_tokens)),
            ))),
          h('h4', { className: 'settings-subtitle' }, 'По дням (время)'),
          h('div', { className: 'usage-chart' },
            daily.map((item) => h('div', { className: 'usage-chart-row' },
              h('span', { className: 'usage-chart-date' }, item.date),
              h('div', { className: 'usage-chart-bar' },
                h('div', {
                  className: 'usage-chart-fill',
                  style: { width: `${Math.max(2, (item.duration_ms / maxDaily) * 100)}%` },
                  title: `${formatDuration(item.duration_ms)} · ${formatNumber(item.total_tokens)} токенов`,
                }),
              ),
              h('span', { className: 'usage-chart-value' }, formatDuration(item.duration_ms)),
            )),
          ),
        );
      }
    }
    mount(host, children);
  }

  render();
  load();
  return host;
}
