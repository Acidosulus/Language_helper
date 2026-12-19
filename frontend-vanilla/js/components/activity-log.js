import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';

const ENGINE_LABELS = {
  google: 'Google',
  yandex: 'Yandex',
  youtube: 'YouTube',
  wikipedia: 'Wikipedia',
};

function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString('ru-RU');
}

function engineLabel(value) {
  return ENGINE_LABELS[value] || value || '—';
}

function safeLink(url) {
  const text = url || '—';
  if (/^https?:\/\//i.test(url || '')) {
    return h('a', { href: url, target: '_blank', rel: 'noopener noreferrer', className: 'activity-link' }, text);
  }
  return text;
}

function createActivityLog(config) {
  const state = {
    q: '',
    engine: '',
    sort: config.sorts[0].value,
    order: 'desc',
    items: [],
    total: 0,
    histogram: [],
    loading: true,
    loadingMore: false,
    clearing: false,
    error: '',
  };
  const host = h('div', { className: 'activity-log' });
  const resultsHost = h('div');
  let statusEl = null;
  let clearBtn = null;
  let filterTimer = null;

  function renderHistogram() {
    if (state.loading) return null;
    const histogram = state.histogram || [];
    const children = [h('h4', { className: 'settings-subtitle' }, config.histogramTitle)];
    if (!histogram.length) {
      children.push(h('p', { className: 'settings-hint' }, 'Нет данных для гистограммы.'));
      return children;
    }
    const max = Math.max(1, ...histogram.map((item) => Number(item.count) || 0));
    const rows = histogram.map((item) => {
      const count = Number(item.count) || 0;
      const label = config.histogramLabel ? config.histogramLabel(item.label) : item.label;
      return h('div', { className: 'usage-chart-row activity-chart-row' },
        h('span', { className: 'usage-chart-date activity-chart-label', title: label }, label),
        h('div', { className: 'usage-chart-bar' },
          h('div', {
            className: 'usage-chart-fill',
            style: { width: `${Math.max(2, (count / max) * 100)}%` },
            title: `${label}: ${count}`,
          }),
        ),
        h('span', { className: 'usage-chart-value' }, String(count)),
      );
    });
    children.push(h('div', { className: 'usage-chart' }, rows));
    return children;
  }

  function renderResults() {
    if (statusEl) {
      if (state.loading) statusEl.textContent = 'Загрузка…';
      else if (state.error) statusEl.textContent = '';
      else statusEl.textContent = `Записей: ${state.total}`;
    }
    if (clearBtn) {
      clearBtn.disabled = state.clearing;
      clearBtn.textContent = state.clearing ? 'Очищаем…' : 'Очистить историю';
    }

    const children = [];
    if (state.error) children.push(h('div', { className: 'error' }, state.error));
    children.push(renderHistogram());

    if (state.loading) {
      children.push(h('p', { className: 'settings-hint' }, 'Загрузка…'));
    } else if (!state.error && state.items.length === 0) {
      children.push(h('p', { className: 'settings-hint' }, config.emptyText));
    } else if (state.items.length > 0) {
      children.push(h('div', { className: 'table-responsive' },
        h('table', { className: 'table table-sm usage-table activity-table' },
          h('thead', null, h('tr', null, config.headers.map((title) => h('th', null, title)))),
          h('tbody', null, state.items.map((item) => h('tr', null, config.renderCells(item)))),
        ),
      ));
      if (state.items.length < state.total) {
        children.push(h('div', { className: 'settings-actions' },
          h('button', {
            type: 'button',
            className: 'nav-button secondary',
            disabled: state.loadingMore,
            onclick: () => load({ append: true }),
          }, state.loadingMore ? 'Загружаем…' : `Показать ещё (осталось ${state.total - state.items.length})`),
        ));
      }
    }
    mount(resultsHost, children);
  }

  async function load({ append = false } = {}) {
    if (append) state.loadingMore = true;
    else state.loading = true;
    state.error = '';
    renderResults();
    try {
      const params = new URLSearchParams();
      params.set('sort', state.sort);
      params.set('order', state.order);
      params.set('limit', String(config.pageSize || 100));
      params.set('offset', String(append ? state.items.length : 0));
      if (state.q.trim()) params.set('q', state.q.trim());
      if (config.engineFilter && state.engine) params.set('engine', state.engine);

      const res = await apiFetch(`${config.endpoint}?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.total = Number(data.total) || 0;
      state.histogram = data.histogram || [];
      const incoming = data.items || [];
      state.items = append ? [...state.items, ...incoming] : incoming;
    } catch (e) {
      console.error(`Failed to load ${config.endpoint}`, e);
      state.error = 'Не удалось загрузить журнал.';
    } finally {
      state.loading = false;
      state.loadingMore = false;
      renderResults();
    }
  }

  async function clearHistory() {
    if (!window.confirm('Очистить всю историю?')) return;
    state.clearing = true;
    state.error = '';
    renderResults();
    try {
      const res = await apiFetch(config.endpoint, { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.items = [];
      state.total = 0;
      state.histogram = [];
    } catch (e) {
      console.error(`Failed to clear ${config.endpoint}`, e);
      state.error = 'Не удалось очистить историю.';
    } finally {
      state.clearing = false;
      renderResults();
    }
  }

  const filterInput = h('input', {
    type: 'text',
    className: 'form-control activity-filter',
    placeholder: config.filterPlaceholder,
    oninput: (e) => {
      state.q = e.target.value;
      if (filterTimer) clearTimeout(filterTimer);
      filterTimer = setTimeout(() => { filterTimer = null; load(); }, 350);
    },
    onkeydown: (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (filterTimer) { clearTimeout(filterTimer); filterTimer = null; }
        state.q = e.target.value;
        load();
      }
    },
  });

  const engineSelect = config.engineFilter
    ? h('select', {
        className: 'form-select activity-select',
        onchange: (e) => { state.engine = e.target.value; load(); },
      },
      h('option', { value: '' }, 'Все поисковики'),
      config.engines.map((value) => h('option', { value }, engineLabel(value))),
    )
    : null;

  const sortSelect = h('select', {
    className: 'form-select activity-select',
    onchange: (e) => { state.sort = e.target.value; load(); },
  }, config.sorts.map((opt) => h('option', { value: opt.value }, opt.label)));

  const orderBtn = h('button', {
    type: 'button',
    className: 'nav-button secondary small',
    title: 'Изменить направление сортировки',
    onclick: () => {
      state.order = state.order === 'desc' ? 'asc' : 'desc';
      orderBtn.textContent = state.order === 'desc' ? '↓' : '↑';
      load();
    },
  }, '↓');

  clearBtn = h('button', {
    type: 'button',
    className: 'nav-button secondary small',
    onclick: clearHistory,
  }, 'Очистить историю');

  statusEl = h('span', { className: 'settings-hint activity-status' }, '');

  const toolbar = h('div', { className: 'usage-toolbar activity-toolbar' },
    h('span', null, 'Фильтр:'),
    filterInput,
    engineSelect,
    h('span', null, 'Сортировка:'),
    sortSelect,
    orderBtn,
    clearBtn,
    statusEl,
  );

  host.appendChild(toolbar);
  host.appendChild(resultsHost);

  renderResults();
  load();

  return host;
}

export function createClickLog() {
  return createActivityLog({
    endpoint: '/account/click-log',
    histogramTitle: 'Частота переходов по ссылкам',
    filterPlaceholder: 'Фильтр по ссылке или плитке…',
    emptyText: 'Переходов пока нет. Включите журнал в настройках, чтобы фиксировать клики по плиткам.',
    headers: ['Время', 'Плитка', 'Ссылка'],
    sorts: [
      { value: 'time', label: 'По времени' },
      { value: 'url', label: 'По ссылке' },
      { value: 'tile', label: 'По плитке' },
    ],
    renderCells: (item) => [
      h('td', null, formatDateTime(item.created_at)),
      h('td', null, item.tile_name || (item.tile_id != null ? `#${item.tile_id}` : '—')),
      h('td', null, safeLink(item.url)),
    ],
  });
}

export function createSearchLog() {
  return createActivityLog({
    endpoint: '/account/search-log',
    histogramTitle: 'Частота пользования поисковыми системами',
    filterPlaceholder: 'Фильтр по запросу или поисковику…',
    emptyText: 'Поисковых запросов пока нет. Включите журнал в настройках, чтобы фиксировать поиск.',
    headers: ['Время', 'Поисковая система', 'Запрос'],
    engineFilter: true,
    engines: Object.keys(ENGINE_LABELS),
    histogramLabel: engineLabel,
    sorts: [
      { value: 'time', label: 'По времени' },
      { value: 'query', label: 'По запросу' },
      { value: 'engine', label: 'По поисковику' },
    ],
    renderCells: (item) => [
      h('td', null, formatDateTime(item.created_at)),
      h('td', null, engineLabel(item.engine)),
      h('td', null, item.query),
    ],
  });
}
