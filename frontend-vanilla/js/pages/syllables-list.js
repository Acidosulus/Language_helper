import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';

const limit = 10;

export async function renderSyllablesListPage(root) {
  const state = { syllables: [], loading: true, page: 1, totalPages: 1, wordPart: '', isSearching: false, readyStatus: 0 };
  const host = h('div', { className: 'container mt-4' });
  root.appendChild(host);

  let debounce = null;
  let searchInput;

  async function fetchSyllables(forcedPage) {
    try {
      const currentPage = forcedPage || state.page;
      const offset = (currentPage - 1) * limit;
      const url = `/syllables/search?ready=${state.readyStatus}&word_part=${encodeURIComponent(state.wordPart)}&limit=${limit}&offset=${offset}`;
      state.isSearching = true;
      const resp = await apiFetch(url);
      const data = await resp.json();
      state.syllables = Array.isArray(data) ? data : (data || []);
      state.totalPages = Math.ceil(100 / limit);
    } catch (error) {
      console.error('Error fetching syllables:', error);
    } finally {
      state.loading = false;
      state.isSearching = false;
      render();
    }
  }

  async function handleDelete(id) {
    if (!window.confirm('Are you sure you want to delete this syllable?')) return;
    try {
      await apiFetch(`/syllable/${id}`, { method: 'DELETE' });
      fetchSyllables();
    } catch (error) {
      console.error('Error deleting syllable:', error);
    }
  }

  async function markLearned(id, learned) {
    try {
      await apiFetch(learned ? '/syllables/learned' : '/syllables/unlearned', {
        method: 'POST',
        body: { syllable_id: id },
      });
      fetchSyllables();
    } catch (error) {
      console.error('Error marking as learned:', error);
    }
  }

  function renderRows() {
    if (!state.syllables.length) {
      return [h('tr', null, h('td', { colspan: '4', className: 'text-center' }, 'No syllables found. Add your first syllable!'))];
    }
    return state.syllables.map((syllable) => h('tr', null,
      h('td', null, syllable.syllable_id),
      h('td', null, syllable.word),
      h('td', null, syllable.translations),
      h('td', null, h('div', { className: 'd-flex flex-column gap-1', style: { minWidth: '100px' } },
        h('a', { href: `/syllables/${syllable.syllable_id}`, className: 'btn btn-sm btn-info me-1' }, 'View'),
        h('a', { href: `/syllables/${syllable.syllable_id}/edit`, className: 'btn btn-sm btn-warning me-1' }, 'Edit'),
        h('button', { className: 'btn btn-sm btn-success me-1', title: 'Mark as Learned', onclick: () => markLearned(syllable.syllable_id, true) }, '✓ Learned'),
        h('button', { className: 'btn btn-sm btn-outline-secondary me-1', title: 'Mark as Unlearned', onclick: () => markLearned(syllable.syllable_id, false) }, '× Unlearned'),
        h('button', { className: 'btn btn-sm btn-danger', title: 'Delete', onclick: () => handleDelete(syllable.syllable_id) }, 'Delete'),
      )),
    ));
  }

  function renderPagination() {
    if (state.totalPages <= 1) return null;
    const pages = [];
    for (let p = 1; p <= state.totalPages; p += 1) pages.push(p);
    const go = (p) => { if (p < 1 || p > state.totalPages) return; state.page = p; fetchSyllables(); };
    return h('nav', null, h('ul', { className: 'pagination justify-content-center' },
      h('li', { className: `page-item ${state.page === 1 ? 'disabled' : ''}` },
        h('button', { className: 'page-link', disabled: state.page === 1, onclick: () => go(state.page - 1) }, 'Previous')),
      pages.map((p) => h('li', { className: `page-item ${state.page === p ? 'active' : ''}` },
        h('button', { className: 'page-link', onclick: () => go(p) }, String(p)))),
      h('li', { className: `page-item ${state.page === state.totalPages ? 'disabled' : ''}` },
        h('button', { className: 'page-link', disabled: state.page === state.totalPages, onclick: () => go(state.page + 1) }, 'Next')),
    ));
  }

  function render() {
    mount(host);
    if (state.loading) {
      host.appendChild(h('div', null, 'Loading...'));
      return;
    }
    searchInput = h('input', {
      type: 'text',
      className: 'form-control',
      placeholder: 'Введите часть слова...',
      value: state.wordPart,
      style: { maxWidth: '320px', textTransform: 'lowercase' },
      oninput: (e) => {
        state.wordPart = e.target.value.toLowerCase();
        clearTimeout(debounce);
        debounce = setTimeout(() => {
          state.page = 1;
          fetchSyllables(1);
        }, 350);
      },
    });

    const toggleBtn = h('button', {
      className: `btn ${state.readyStatus === 0 ? 'btn-warning' : 'btn-success'}`,
      title: state.readyStatus === 0 ? 'Learn' : 'Learned',
      onclick: () => {
        state.readyStatus = state.readyStatus === 0 ? 1 : 0;
        state.page = 1;
        fetchSyllables(1);
      },
    }, state.readyStatus === 0 ? 'Learn' : 'Learned');

    mount(host,
      h('div', { className: 'd-flex justify-content-between align-items-center mb-4' },
        h('div', { className: 'd-flex align-items-center gap-2', style: { flex: 1 } },
          searchInput,
          h('button', { className: 'btn btn-primary', disabled: state.isSearching, onclick: () => { state.page = 1; fetchSyllables(1); } }, 'Искать'),
          h('button', { className: 'btn btn-secondary', disabled: state.isSearching && state.wordPart === '', onclick: () => { state.wordPart = ''; state.page = 1; fetchSyllables(1); } }, 'Очистить'),
          toggleBtn,
        ),
        h('div', { className: 'd-flex gap-2' },
          h('a', { href: '/syllables/learn', className: 'btn btn-success' }, 'Learn Words'),
          h('a', { href: '/syllables/new', className: 'btn btn-primary' }, 'Add New Word'),
        ),
      ),
      h('div', { className: 'table-responsive' },
        h('table', { className: 'table table-striped' },
          h('thead', null, h('tr', null, h('th', null, 'ID'), h('th', null, 'Text'), h('th', null, 'Translation'), h('th', null, 'Actions'))),
          h('tbody', null, renderRows()),
        ),
      ),
      renderPagination(),
    );
  }

  render();
  await fetchSyllables();
}
