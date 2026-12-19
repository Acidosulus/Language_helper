import { h } from '../core/dom.js';
import { apiFetch } from '../core/api.js';

const searchEngines = {
  google: 'https://www.google.com/search?q=',
  yandex: 'https://yandex.com/search/?text=',
  youtube: 'https://www.youtube.com/results?search_query=',
  wikipedia: 'https://ru.wikipedia.org/w/index.php?search=',
};

const labels = {
  google: 'Google',
  yandex: 'Yandex',
  youtube: 'YouTube',
  wikipedia: 'Wikipedia',
};

export function createSearchBar() {
  const queries = { google: '', yandex: '', youtube: '', wikipedia: '' };

  const runSearch = (engine) => {
    const query = queries[engine].trim();
    if (!query) return;
    window.open(`${searchEngines[engine]}${encodeURIComponent(query)}`, '_blank');
    apiFetch('/activity/search', {
      method: 'POST',
      body: { engine, query },
      keepalive: true,
    }).catch(() => {});
  };

  const groups = Object.keys(labels).map((key) => {
    const label = labels[key];
    const input = h('input', {
      className: 'form-control',
      placeholder: `Search with ${label}...`,
      value: '',
      oninput: (e) => {
        queries[key] = e.target.value;
        searchBtn.disabled = !queries[key].trim();
      },
      onkeydown: (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          runSearch(key);
        }
      },
    });
    const clearBtn = h('button', {
      type: 'button',
      className: 'btn btn-outline-secondary',
      title: 'Clear',
      onclick: () => {
        queries[key] = '';
        input.value = '';
        searchBtn.disabled = true;
      },
    }, '✕');
    const searchBtn = h('button', {
      type: 'button',
      className: 'btn btn-primary',
      title: `Search with ${label}`,
      disabled: true,
      onclick: () => runSearch(key),
    }, '🔍');

    return h('div', { className: 'search-group' },
      h('div', { className: 'input-group' },
        h('span', { className: 'input-group-text' }, label),
        input,
        clearBtn,
        searchBtn,
      ),
    );
  });

  return h('div', { className: 'search-container' }, groups);
}
