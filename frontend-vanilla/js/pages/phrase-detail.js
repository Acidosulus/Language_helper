import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { getUser } from '../core/auth.js';

export async function renderPhraseDetailPage(root, params) {
  const user = getUser();
  if (!user) {
    root.appendChild(h('div', null, 'Please log in to view this phrase.'));
    return;
  }
  const host = h('div');
  root.appendChild(host);
  mount(host, h('div', null, 'Loading phrase...'));

  try {
    const resp = await apiFetch(`/phrase?id_phrase=${encodeURIComponent(params.id_phrase)}`);
    if (!resp.ok) throw new Error('Failed to fetch phrase');
    const phrase = await resp.json();
    mount(host,
      h('div', { className: 'phrase-detail' },
        h('div', { style: { marginBottom: '20px' } },
          h('a', { href: '/phrases', className: 'back-link' }, '\u2190 Back to Phrases'),
        ),
        h('div', { className: 'phrase-card' },
          h('div', { className: 'phrase-original' },
            h('h3', null, 'Original'),
            h('p', null, phrase.phrase),
          ),
          h('div', { className: 'phrase-translation' },
            h('h3', null, 'Translation'),
            h('p', null, phrase.translation || 'No translation available'),
          ),
          phrase.context ? h('div', { className: 'phrase-context' },
            h('h3', null, 'Context'),
            h('p', null, phrase.context),
          ) : null,
        ),
      ),
    );
  } catch (err) {
    mount(host, h('div', { className: 'error' }, err.message));
  }
}
