import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { getUser } from '../core/auth.js';

export async function renderBooksListPage(root) {
  const user = getUser();
  const state = { books: [], loading: true, error: null, lastBook: null, actionError: null, deletingId: null };
  const host = h('div', { className: 'container mt-4' });
  root.appendChild(host);

  async function fetchBooks() {
    try {
      const resp = await apiFetch('/books');
      if (!resp.ok) throw new Error('Failed to fetch books');
      state.books = await resp.json();
    } catch (err) {
      console.error('Error fetching books:', err);
      state.error = err.message;
    } finally {
      state.loading = false;
      render();
    }
  }

  async function fetchLastBook() {
    try {
      const resp = await apiFetch('/book/last');
      if (!resp.ok) return;
      state.lastBook = await resp.json();
      render();
    } catch (err) {
      console.warn('Unable to fetch last opened book:', err);
    }
  }

  async function handleDelete(book) {
    if (!window.confirm(`Удалить книгу «${book.book_name}»? Это действие необратимо.`)) return;
    state.actionError = null;
    state.deletingId = book.id_book;
    render();
    try {
      const resp = await apiFetch(`/books/${book.id_book}`, { method: 'DELETE' });
      if (!resp.ok) {
        let detail = `Ошибка удаления (${resp.status})`;
        try {
          const data = await resp.json();
          if (data.detail) detail = data.detail;
        } catch (_) { /* ignore */ }
        throw new Error(detail);
      }
      state.books = state.books.filter((item) => item.id_book !== book.id_book);
      if (state.lastBook && state.lastBook.id_book === book.id_book) state.lastBook = null;
    } catch (err) {
      console.error('Error deleting book:', err);
      state.actionError = err.message || 'Не удалось удалить книгу.';
    } finally {
      state.deletingId = null;
      render();
    }
  }

  function render() {
    mount(host);
    if (state.loading) {
      host.className = 'container mt-5 text-center';
      mount(host,
        h('div', { className: 'spinner-border text-primary', role: 'status' },
          h('span', { className: 'visually-hidden' }, 'Loading...')),
        h('p', { className: 'mt-2' }, 'Loading books...'),
      );
      return;
    }
    host.className = 'container mt-4';
    if (state.error) {
      mount(host, h('div', { className: 'alert alert-danger' }, `Error: ${state.error}`));
      return;
    }
    mount(host,
      h('h2', null, 'Books'),
      user ? h('div', { className: 'mb-3' },
        state.lastBook ? h('a', { href: `/books/${state.lastBook.id_book}/read`, className: 'btn btn-success me-2' }, `Read: ${state.lastBook.book_name}`) : null,
        h('a', { href: '/books/add', className: 'btn btn-primary' }, 'Add New Book'),
      ) : null,
      state.actionError ? h('div', { className: 'alert alert-danger', role: 'alert' }, state.actionError) : null,
      h('div', { className: 'list-group' },
        state.books.map((book) => h('div', { className: 'list-group-item' },
          h('div', { className: 'd-flex justify-content-between align-items-center' },
            h('div', null,
              h('h5', { className: 'mb-1' }, book.book_name),
              h('small', { className: 'text-muted' }, `Added on: ${new Date(book.dt).toLocaleDateString()}`),
              h('div', null, h('small', { className: 'text-muted' }, `Paragraphs: ${book.Min_Paragraph_Number} - ${book.Max_Paragraph_Number}`)),
            ),
            h('div', { className: 'd-flex gap-2' },
              h('a', { href: `/books/${book.id_book}/read`, className: 'btn btn-sm btn-success' }, 'Read'),
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-secondary',
                disabled: state.deletingId === book.id_book,
                onclick: () => handleDelete(book),
              }, state.deletingId === book.id_book ? 'Deleting…' : 'Delete'),
              h('a', { href: `/books/${book.id_book}`, className: 'btn btn-sm btn-outline-secondary' }, 'View Details'),
            ),
          ),
        )),
      ),
    );
  }

  render();
  await fetchBooks();
  if (user) fetchLastBook();
}
