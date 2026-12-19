import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { navigate } from '../core/router.js';

export async function renderSyllableDetailPage(root, params) {
  const host = h('div', { className: 'container mt-4' }, 'Loading...');
  root.appendChild(host);
  const id = params.id;
  let syllable = null;
  let error = '';

  try {
    const resp = await apiFetch(`/syllable?syllable_id=${encodeURIComponent(id)}`);
    if (!resp.ok) throw new Error(`Failed to fetch syllable: ${resp.status}`);
    syllable = await resp.json();
  } catch (err) {
    error = 'Failed to load syllable';
    console.error(err);
  }

  if (!syllable) {
    mount(host,
      error ? h('div', { className: 'alert alert-danger', role: 'alert' }, error) : null,
      h('div', { className: 'alert alert-warning' }, 'Syllable not found'),
      h('a', { href: '/syllables', className: 'btn btn-secondary' }, 'Back to Syllables'),
    );
    return;
  }

  async function handleDelete() {
    if (!window.confirm('Are you sure you want to delete this syllable?')) return;
    try {
      const resp = await apiFetch(`/syllable/${encodeURIComponent(id)}`, { method: 'DELETE' });
      if (!resp.ok) throw new Error('Failed to delete syllable');
      navigate('/syllables');
    } catch (err) {
      error = 'Failed to delete syllable';
      console.error(err);
      render();
    }
  }

  function render() {
    const lines = String(syllable.translations || '').split('\n');
    mount(host,
      error ? h('div', { className: 'alert alert-danger', role: 'alert' }, error) : null,
      h('div', { className: 'card' },
        h('div', { className: 'card-header d-flex justify-content-between align-items-center' },
          h('div', null,
            h('h2', { className: 'mb-0' }, syllable.word),
            syllable.transcription ? h('div', { className: 'text-muted' }, syllable.transcription) : null,
          ),
          h('div', null,
            h('a', { href: `/syllables/${id}/edit`, className: 'btn btn-warning me-2' }, 'Edit'),
            h('button', { onclick: handleDelete, className: 'btn btn-danger' }, 'Delete'),
          ),
        ),
        h('div', { className: 'card-body' },
          h('div', { className: 'mb-4' },
            h('h5', null, 'Translations:'),
            h('div', { className: 'ms-3' }, lines.map((line, i) => h('p', { className: 'mb-1' }, line))),
          ),
          syllable.paragraphs && syllable.paragraphs.length > 0 ? h('div', { className: 'mt-4' },
            h('h5', null, 'Examples:'),
            syllable.paragraphs.map((paragraph, index) => h('div', { className: 'card mb-3' },
              h('div', { className: 'card-body' },
                h('p', { className: 'card-text' }, paragraph.example),
                h('p', { className: 'card-text text-muted' }, paragraph.translate),
              ),
            )),
          ) : null,
          h('div', { className: 'mt-4 text-muted small' },
            h('div', null, `Show count: ${syllable.show_count || 0}`),
            h('div', null, `Last viewed: ${new Date(syllable.last_view).toLocaleString()}`),
          ),
        ),
        h('div', { className: 'card-footer' },
          h('a', { href: '/syllables', className: 'btn btn-secondary' }, 'Back to List'),
        ),
      ),
    );
  }

  render();
}
