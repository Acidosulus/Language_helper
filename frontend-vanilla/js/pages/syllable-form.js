import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { navigate } from '../core/router.js';

export async function renderSyllableFormPage(root, params) {
  const id = params.id || null;
  const state = {
    loading: !!id,
    error: '',
    syllable: { word: '', transcription: '', translations: '', examples: '', paragraphs: [] },
    loadingWoooordhunt: false,
    newParagraph: { example: '', translate: '' },
  };
  const host = h('div', { className: 'container mt-4' });
  root.appendChild(host);

  if (id) {
    try {
      const resp = await apiFetch(`/syllable?syllable_id=${encodeURIComponent(id)}`);
      if (!resp.ok) throw new Error('Failed to fetch syllable');
      const data = await resp.json();
      state.syllable = { ...state.syllable, ...data, paragraphs: Array.isArray(data.paragraphs) ? data.paragraphs : [] };
    } catch (err) {
      state.error = 'Failed to load syllable';
      console.error(err);
    } finally {
      state.loading = false;
    }
  }

  async function fetchFromWoooordhunt() {
    state.error = '';
    const w = (state.syllable.word || '').trim();
    if (!w) { state.error = 'Please enter a word first'; render(); return; }
    try {
      state.loadingWoooordhunt = true; render();
      const resp = await apiFetch(`/word_from_wooordhunt?word=${encodeURIComponent(w)}`);
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Failed to fetch from woooordhunt');
      state.syllable = {
        word: data.word || w,
        transcription: data.transcription || '',
        translations: data.translations || '',
        examples: data.examples || '',
        paragraphs: Array.isArray(data.paragraphs) ? data.paragraphs : [],
      };
    } catch (err) {
      console.error('wooordhunt fetch error:', err);
      state.error = err.message || 'Failed to fetch from woooordhunt';
    } finally {
      state.loadingWoooordhunt = false; render();
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    state.error = '';
    const s = state.syllable;
    const payload = {
      word: s.word || '',
      transcription: s.transcription || '',
      translations: s.translations || '',
      examples: s.examples || '',
      syllable_id: id ? parseInt(id, 10) : null,
      paragraphs: (s.paragraphs || []).map((p, index) => ({
        paragraph_id: p.paragraph_id ? parseInt(p.paragraph_id, 10) : null,
        example: p.example || '',
        translate: p.translate || '',
        sequence: typeof p.sequence === 'number' ? p.sequence : index,
        syllable_id: id ? parseInt(id, 10) : null,
      })),
    };
    try {
      const resp = await apiFetch('/syllable', { method: 'POST', body: payload });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || 'Failed to save syllable');
      navigate('/syllables');
    } catch (err) {
      state.error = err.message || 'An error occurred';
      console.error('Error saving syllable:', err);
      render();
    }
  }

  function render() {
    mount(host);
    if (state.loading) { host.appendChild(h('div', null, 'Loading...')); return; }
    const s = state.syllable;
    const paraInputs = {};

    const examplesEl = h('div', { className: 'mb-4' },
      h('h4', null, 'Examples'),
      (s.paragraphs || []).map((para, index) => {
        const exInput = h('input', {
          type: 'text', className: 'form-control', value: para.example || '', required: true,
          oninput: (e) => { s.paragraphs[index].example = e.target.value; },
        });
        const trInput = h('input', {
          type: 'text', className: 'form-control', value: para.translate || '', required: true,
          oninput: (e) => { s.paragraphs[index].translate = e.target.value; },
        });
        return h('div', { className: 'card mb-3' },
          h('div', { className: 'card-body' },
            h('div', { className: 'd-flex justify-content-end gap-2 mb-2' },
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-primary',
                onclick: () => {
                  state.newParagraph = { example: para.example, translate: para.translate };
                  s.paragraphs.splice(index, 1);
                  render();
                },
              }, 'Delete'),
              h('button', {
                type: 'button', className: 'btn-close', 'aria-label': 'Remove',
                onclick: () => { s.paragraphs.splice(index, 1); render(); },
              }),
            ),
            h('div', { className: 'mb-3' }, h('label', { className: 'form-label' }, 'Example'), exInput),
            h('div', { className: 'mb-2' }, h('label', { className: 'form-label' }, 'Translation'), trInput),
          ),
        );
      }),
      h('div', { className: 'card' },
        h('div', { className: 'card-body' },
          h('h5', { className: 'card-title' }, 'Add New Example'),
          h('div', { className: 'mb-3' },
            h('label', { className: 'form-label' }, 'Example'),
            h('input', {
              type: 'text', className: 'form-control', placeholder: 'Enter example sentence',
              value: state.newParagraph.example,
              oninput: (e) => { state.newParagraph.example = e.target.value; addBtn.disabled = !canAdd(); },
            }),
          ),
          h('div', { className: 'mb-3' },
            h('label', { className: 'form-label' }, 'Translation'),
            h('input', {
              type: 'text', className: 'form-control', placeholder: 'Enter translation',
              value: state.newParagraph.translate,
              oninput: (e) => { state.newParagraph.translate = e.target.value; addBtn.disabled = !canAdd(); },
            }),
          ),
          addBtn = h('button', {
            type: 'button', className: 'btn btn-primary', disabled: !canAdd(),
            onclick: () => {
              const ex = state.newParagraph.example.trim();
              const tr = state.newParagraph.translate.trim();
              if (!ex || !tr) return;
              s.paragraphs.push({
                paragraph_id: null, example: ex, translate: tr,
                syllable_id: id ? parseInt(id, 10) : null, sequence: s.paragraphs.length,
              });
              state.newParagraph = { example: '', translate: '' };
              render();
            },
          }, 'Add Example'),
        ),
      ),
    );

    function canAdd() {
      return !!(state.newParagraph.example.trim() && state.newParagraph.translate.trim());
    }
    var addBtn;

    const wordInput = h('input', {
      type: 'text', className: 'form-control', id: 'word', required: true, value: s.word || '',
      oninput: (e) => { s.word = e.target.value; whBtn.disabled = !(s.word || '').trim() || state.loadingWoooordhunt; },
    });
    const whBtn = h('button', {
      type: 'button', className: 'btn btn-sm btn-outline-secondary',
      title: 'Fetch data from woooordhunt',
      disabled: !(s.word || '').trim() || state.loadingWoooordhunt,
      onclick: fetchFromWoooordhunt,
    }, state.loadingWoooordhunt ? 'Loading…' : 'wooordhunt');

    mount(host,
      h('h2', null, id ? 'Edit Word' : 'Add New Word'),
      state.error ? h('div', { className: 'alert alert-danger', role: 'alert' }, state.error) : null,
      h('form', { onsubmit: handleSubmit },
        h('div', { className: 'mb-3' },
          h('label', { htmlFor: 'word', className: 'form-label' }, 'Word'),
          wordInput,
          h('div', { className: 'mt-2' }, whBtn),
        ),
        h('div', { className: 'mb-3' },
          h('label', { htmlFor: 'transcription', className: 'form-label' }, 'Transcription'),
          h('input', {
            type: 'text', className: 'form-control', id: 'transcription', placeholder: 'e.g., |ɪmˈbjuː|',
            value: s.transcription || '', oninput: (e) => { s.transcription = e.target.value; },
          }),
        ),
        h('div', { className: 'mb-3' },
          h('label', { htmlFor: 'translations', className: 'form-label' }, 'Translations (one per line)'),
          h('textarea', {
            className: 'form-control', id: 'translations', rows: '5', required: true,
            value: s.translations || '', oninput: (e) => { s.translations = e.target.value; },
          }),
        ),
        examplesEl,
        h('div', { className: 'mt-4' },
          h('button', { type: 'submit', className: 'btn btn-primary me-2' }, id ? 'Update' : 'Save'),
          h('button', { type: 'button', className: 'btn btn-secondary', onclick: () => navigate('/syllables') }, 'Cancel'),
        ),
      ),
    );
  }

  // Wait: addBtn is referenced before initialization in the object literal closures.
  // Because render() rebuilds synchronously, hoist by declaring before use.
  render();
}
