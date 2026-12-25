import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { navigate } from '../core/router.js';

const ACCEPTED_EXTENSIONS = '.txt,.fb2,.epub';

export function renderBookImportPage(root) {
  const state = { file: null, bookName: '', loading: false, error: '' };
  const host = h('div', { className: 'container mt-4' });
  root.appendChild(host);
  let submitBtn = null;

  function updateSubmitState() {
    if (submitBtn) submitBtn.disabled = state.loading || !state.file;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    state.error = '';
    if (!state.file) {
      state.error = 'Выберите файл книги.';
      render();
      return;
    }
    state.loading = true;
    render();
    try {
      const formData = new FormData();
      formData.append('file', state.file);
      if (state.bookName.trim()) formData.append('book_name', state.bookName.trim());
      const resp = await apiFetch('/books/import', { method: 'POST', body: formData });
      let data = {};
      try { data = await resp.json(); } catch (_) { data = {}; }
      if (!resp.ok) throw new Error(data.detail || `Ошибка загрузки (${resp.status})`);
      navigate(`/books/${data.id_book}/read`);
    } catch (err) {
      console.error('Book import failed:', err);
      state.error = err.message || 'Не удалось импортировать книгу.';
      state.loading = false;
      render();
    }
  }

  function render() {
    submitBtn = h('button', {
      type: 'submit', className: 'btn btn-primary me-2', disabled: state.loading || !state.file,
    }, state.loading ? 'Загружаем…' : 'Загрузить книгу');
    mount(host,
      h('h2', null, 'Добавить книгу'),
      state.error ? h('div', { className: 'alert alert-danger', role: 'alert' }, state.error) : null,
      h('form', { onsubmit: handleSubmit },
        h('div', { className: 'mb-3' },
          h('label', { htmlFor: 'book_name', className: 'form-label' }, 'Название книги (необязательно)'),
          h('input', {
            type: 'text', className: 'form-control', id: 'book_name', name: 'book_name',
            value: state.bookName, disabled: state.loading,
            placeholder: 'Если оставить пустым, возьмём название из файла',
            oninput: (e) => { state.bookName = e.target.value; },
          }),
        ),
        h('div', { className: 'mb-3' },
          h('label', { htmlFor: 'book_file', className: 'form-label' }, 'Файл книги'),
          h('input', {
            type: 'file', className: 'form-control', id: 'book_file', name: 'file',
            accept: ACCEPTED_EXTENSIONS, disabled: state.loading,
            onchange: (e) => {
              state.file = (e.target.files && e.target.files[0]) || null;
              state.error = '';
              updateSubmitState();
            },
          }),
          state.file ? h('div', { className: 'form-text' }, `Выбран файл: ${state.file.name}`) : null,
          h('div', { className: 'form-text' }, 'Поддерживаются форматы .txt, .fb2 и .epub, размер до 20 МБ.'),
        ),
        h('div', { className: 'mt-4' },
          submitBtn,
          h('a', { href: '/books', className: 'btn btn-secondary' }, 'Отмена'),
        ),
      ),
    );
  }

  render();
}
