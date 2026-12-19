import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { getUser } from '../core/auth.js';

export async function renderPhrasesListPage(root) {
  const user = getUser();
  if (!user) {
    root.appendChild(h('div', null, 'Please log in to view phrases.'));
    return;
  }

  const host = h('div', { className: 'phrases-container' });
  root.appendChild(host);

  let phrases = [];
  let loading = true;
  let error = '';
  let showAddForm = false;

  async function loadPhrases() {
    try {
      const resp = await apiFetch('/phrases');
      if (!resp.ok) throw new Error('Failed to fetch phrases');
      phrases = await resp.json();
      error = '';
    } catch (err) {
      error = err.message;
    } finally {
      loading = false;
    }
    render();
  }

  async function submitPhrase(e, phrase, translation) {
    e.preventDefault();
    try {
      const resp = await apiFetch('/phrase', {
        method: 'POST',
        body: { phrase, translation },
      });
      if (!resp.ok) throw new Error('Failed to add phrase');
      const data = await resp.json();
      phrases = [...phrases, data];
      showAddForm = false;
      error = '';
      render();
    } catch (err) {
      error = err.message;
      render();
    }
  }

  function renderAddForm() {
    const phraseInput = h('input', { type: 'text', id: 'phrase', name: 'phrase', required: true });
    const translationInput = h('input', { type: 'text', id: 'translation', name: 'translation' });
    return h('div', { className: 'add-phrase-form' },
      h('h3', null, 'Add New Phrase'),
      h('form', {
        onsubmit: (e) => submitPhrase(e, phraseInput.value, translationInput.value),
      },
        h('div', { className: 'form-group' }, h('label', { htmlFor: 'phrase' }, 'Phrase:'), phraseInput),
        h('div', { className: 'form-group' }, h('label', { htmlFor: 'translation' }, 'Translation:'), translationInput),
        h('div', { className: 'form-actions' },
          h('button', { type: 'submit', className: 'btn' }, 'Save'),
          h('button', { type: 'button', className: 'btn btn-secondary', onclick: () => { showAddForm = false; render(); } }, 'Cancel'),
        ),
      ),
    );
  }

  function render() {
    if (loading) {
      mount(host, h('div', null, 'Loading phrases...'));
      return;
    }
    if (error) {
      mount(host, h('div', { className: 'error' }, error));
      return;
    }

    const header = h('div', { className: 'phrases-header' },
      h('a', { href: '/phrases/learn', className: 'learn-button' }, 'Learn Phrases'),
      h('button', { className: 'btn', style: { marginLeft: 'auto' }, onclick: () => { showAddForm = true; render(); } }, 'Add New Phrase'),
    );

    const body = phrases.length === 0
      ? h('p', null, 'No phrases found. Start adding some!')
      : h('table', { className: 'phrases-table' },
          h('thead', null, h('tr', null, h('th', null, 'Original Text'), h('th', null, 'Translation'), h('th', null, 'Actions'))),
          h('tbody', null, phrases.map((phrase) => h('tr', null,
            h('td', null, phrase.phrase),
            h('td', null, phrase.translation),
            h('td', null, h('a', { href: `/phrases/${phrase.id_phrase}`, className: 'btn', style: { display: 'inline-block' } }, 'View')),
          ))),
        );

    mount(host, header, showAddForm ? renderAddForm() : null, body);
  }

  render();
  await loadPhrases();
}
