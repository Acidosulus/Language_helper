import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { navigate } from '../core/router.js';
import { buildProgressChart } from './book-chart.js';

const formatDate = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString('ru-RU');
};
const formatDateTime = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('ru-RU', {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  });
};

async function readError(res) {
  try {
    const data = await res.json();
    return data.detail || `HTTP ${res.status}`;
  } catch (_) {
    return `HTTP ${res.status}`;
  }
}

export async function renderBookDetailsPage(root, params) {
  const idBook = params.id_book;
  const state = { details: null, loading: true, error: '', actionError: '', busyAction: '' };
  const host = h('div', { className: 'container mt-4' });
  root.appendChild(host);

  async function loadDetails() {
    state.loading = true;
    state.error = '';
    render();
    try {
      const res = await apiFetch(`/books/${idBook}`);
      if (!res.ok) throw new Error(await readError(res));
      state.details = await res.json();
    } catch (err) {
      console.error('Failed to load book details', err);
      state.error = err.message || 'Не удалось загрузить книгу.';
    } finally {
      state.loading = false;
      render();
    }
  }

  async function readFromStart() {
    if (!state.details) return;
    state.actionError = ''; state.busyAction = 'start'; render();
    try {
      const res = await apiFetch('/book/paragraph', {
        method: 'POST',
        body: { id_book: Number(idBook), id_new_paragraph: Number(state.details.min_paragraph ?? 1) },
      });
      if (!res.ok) throw new Error(await readError(res));
      navigate(`/books/${idBook}/read`);
    } catch (err) {
      console.error('Failed to start from beginning', err);
      state.actionError = err.message || 'Не удалось начать чтение с начала.';
    } finally {
      state.busyAction = ''; render();
    }
  }

  async function renameBook() {
    if (!state.details) return;
    const nextName = window.prompt('Новое название книги', state.details.book_name);
    if (nextName == null) return;
    const trimmed = nextName.trim();
    if (!trimmed) { state.actionError = 'Название книги не может быть пустым.'; render(); return; }
    if (trimmed === state.details.book_name) return;
    state.actionError = ''; state.busyAction = 'rename'; render();
    try {
      const res = await apiFetch(`/books/${idBook}`, { method: 'PATCH', body: { book_name: trimmed } });
      if (!res.ok) throw new Error(await readError(res));
      const data = await res.json();
      state.details = { ...state.details, book_name: data.book_name || trimmed };
    } catch (err) {
      console.error('Failed to rename book', err);
      state.actionError = err.message || 'Не удалось переименовать книгу.';
    } finally {
      state.busyAction = ''; render();
    }
  }

  async function resetProgress() {
    if (!state.details) return;
    if (!window.confirm(`Сбросить прогресс книги «${state.details.book_name}»? Позиция чтения и история чтения будут удалены.`)) return;
    state.actionError = ''; state.busyAction = 'reset'; render();
    try {
      const res = await apiFetch(`/books/${idBook}/reset-progress`, { method: 'POST' });
      if (!res.ok) throw new Error(await readError(res));
      await loadDetails();
    } catch (err) {
      console.error('Failed to reset progress', err);
      state.actionError = err.message || 'Не удалось сбросить прогресс.';
    } finally {
      state.busyAction = ''; render();
    }
  }

  async function deleteBook() {
    if (!state.details) return;
    if (!window.confirm(`Удалить книгу «${state.details.book_name}»? Это действие необратимо.`)) return;
    state.actionError = ''; state.busyAction = 'delete'; render();
    try {
      const res = await apiFetch(`/books/${idBook}`, { method: 'DELETE' });
      if (!res.ok) throw new Error(await readError(res));
      navigate('/books');
    } catch (err) {
      console.error('Failed to delete book', err);
      state.actionError = err.message || 'Не удалось удалить книгу.';
    } finally {
      state.busyAction = ''; render();
    }
  }

  function render() {
    mount(host);
    if (state.loading) {
      host.className = 'container mt-4 text-center';
      mount(host,
        h('div', { className: 'spinner-border text-primary', role: 'status' }, h('span', { className: 'visually-hidden' }, 'Loading...')),
        h('p', { className: 'mt-2' }, 'Загрузка книги...'),
      );
      return;
    }
    host.className = 'container mt-4';
    if (state.error) { mount(host, h('div', { className: 'alert alert-danger' }, `Ошибка: ${state.error}`)); return; }
    if (!state.details) { mount(host, h('div', { className: 'alert alert-info' }, 'Книга не найдена.')); return; }

    const d = state.details;
    const progress = Math.max(0, Math.min(100, Number(d.progress_percent) || 0));
    const busy = Boolean(state.busyAction);
    const infoItem = (label, value) => h('div', null, h('span', { className: 'book-details-label' }, label), h('span', null, String(value ?? '—')));

    mount(host,
      h('div', { className: 'd-flex justify-content-between align-items-center mb-3' },
        h('h2', { className: 'mb-0' }, d.book_name),
        h('a', { href: '/books', className: 'btn btn-outline-secondary' }, '← К списку книг'),
      ),
      state.actionError ? h('div', { className: 'alert alert-danger', role: 'alert' }, state.actionError) : null,
      h('div', { className: 'd-flex flex-wrap gap-2 mb-4' },
        h('a', { href: `/books/${idBook}/read`, className: 'btn btn-success' }, 'Продолжить чтение'),
        h('button', { type: 'button', className: 'btn btn-outline-primary', disabled: busy || d.min_paragraph == null, onclick: readFromStart }, state.busyAction === 'start' ? 'Открываем…' : 'Читать с начала'),
        h('button', { type: 'button', className: 'btn btn-outline-secondary', disabled: busy, onclick: renameBook }, state.busyAction === 'rename' ? 'Сохраняем…' : 'Переименовать'),
        h('button', { type: 'button', className: 'btn btn-outline-warning', disabled: busy, onclick: resetProgress }, state.busyAction === 'reset' ? 'Сбрасываем…' : 'Сбросить прогресс'),
        h('button', { type: 'button', className: 'btn btn-outline-danger', disabled: busy, onclick: deleteBook }, state.busyAction === 'delete' ? 'Удаляем…' : 'Удалить'),
      ),
      h('div', { className: 'card mb-4' },
        h('div', { className: 'card-body' },
          h('h5', { className: 'card-title' }, 'Информация о книге'),
          h('div', { className: 'book-details-grid' },
            infoItem('Название', d.book_name),
            infoItem('Дата добавления', formatDate(d.created_at)),
            infoItem('Последнее чтение', formatDateTime(d.last_read_at)),
            infoItem('Количество абзацев', d.total_paragraphs),
            infoItem('Количество предложений', d.sentence_count),
            infoItem('Текущая позиция', d.current_paragraph != null ? `Абзац ${d.current_paragraph}` : '—'),
            infoItem('Прогресс', `${Math.round(progress)}%`),
            infoItem('Прочитано за 24 часа', d.paragraphs_read_24h),
          ),
          h('div', { className: 'progress mt-3', style: { height: '10px' } },
            h('div', { className: 'progress-bar bg-info', role: 'progressbar', style: { width: `${progress}%` }, 'aria-valuenow': String(progress), 'aria-valuemin': '0', 'aria-valuemax': '100' }),
          ),
        ),
      ),
      h('div', { className: 'card mb-4' },
        h('div', { className: 'card-body' },
          h('h5', { className: 'card-title' }, 'Прогресс чтения по датам'),
          h('p', { className: 'settings-hint mb-3' }, 'Динамика с даты начала чтения по сегодняшний день.'),
          buildProgressChart(d.progress_by_date),
        ),
      ),
    );
  }

  render();
  await loadDetails();
}
