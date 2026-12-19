import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';

const STORAGE_PALETTE = [
  '#5b8def', '#43a047', '#e0b400', '#a35de8', '#e05555', '#26a69a', '#ff8a65', '#7986cb',
  '#8d6e63', '#4dd0e1', '#dce775', '#ba68c8', '#90a4ae', '#f06292', '#aed581',
];

function formatNumber(value) { return Number(value || 0).toLocaleString('ru-RU'); }
function colorFor(index) { return STORAGE_PALETTE[index % STORAGE_PALETTE.length]; }

function formatBytes(bytes) {
  const value = Number(bytes || 0);
  if (value <= 0) return '0 Б';
  const units = ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ'];
  let index = 0;
  let size = value;
  while (size >= 1024 && index < units.length - 1) { size /= 1024; index += 1; }
  return `${size.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

export function createStorageStats() {
  const state = { data: null, loading: true, error: '' };
  const host = h('div', { className: 'storage-stats' });

  async function load() {
    state.loading = true; state.error = ''; render();
    try {
      const res = await apiFetch('/account/storage');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.data = await res.json();
    } catch (e) {
      console.error('Failed to load storage stats', e);
      state.error = 'Не удалось загрузить статистику хранилища.';
    } finally {
      state.loading = false; render();
    }
  }

  function render() {
    const data = state.data;
    const total = Math.max(1, data?.total_bytes || 0);
    const items = (data?.items || []).filter((item) => item.bytes > 0);
    const children = [
      h('p', { className: 'settings-hint' }, 'Приблизительный объём данных пользователя в БД (по размеру строк, без индексов и служебных структур).'),
      state.loading ? h('p', { className: 'settings-hint' }, 'Загрузка…') : null,
      state.error ? h('div', { className: 'error' }, state.error) : null,
    ];
    if (!state.loading && data) {
      children.push(h('div', { className: 'usage-cards' },
        h('div', { className: 'usage-card' }, h('div', { className: 'usage-card-value' }, formatBytes(data.total_bytes)), h('div', { className: 'usage-card-label' }, 'всего')),
        h('div', { className: 'usage-card' }, h('div', { className: 'usage-card-value' }, formatNumber(data.total_rows)), h('div', { className: 'usage-card-label' }, 'записей')),
      ));
      if (!items.length) {
        children.push(h('p', { className: 'settings-hint' }, 'Данных пока нет.'));
      } else {
        children.push(
          h('div', { className: 'table-responsive' },
            h('table', { className: 'table table-sm usage-table' },
              h('thead', null, h('tr', null, h('th', null, 'Объект'), h('th', null, 'Записей'), h('th', null, 'Размер'), h('th', null, 'Доля'))),
              h('tbody', null, items.map((item, index) => h('tr', null,
                h('td', null, h('span', { className: 'usage-dot', style: { background: colorFor(index) } }), item.category),
                h('td', null, formatNumber(item.rows)),
                h('td', null, formatBytes(item.bytes)),
                h('td', null, `${((item.bytes / total) * 100).toFixed(1)}%`),
              ))),
            ),
          ),
          h('h4', { className: 'settings-subtitle' }, 'Распределение'),
          h('div', { className: 'usage-chart' },
            items.map((item, index) => h('div', { className: 'usage-chart-row' },
              h('span', { className: 'usage-chart-date' }, item.category),
              h('div', { className: 'usage-chart-bar' },
                h('div', {
                  className: 'usage-chart-fill',
                  style: { width: `${Math.max(1, (item.bytes / total) * 100)}%`, background: colorFor(index) },
                  title: formatBytes(item.bytes),
                }),
              ),
              h('span', { className: 'usage-chart-value' }, formatBytes(item.bytes)),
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
