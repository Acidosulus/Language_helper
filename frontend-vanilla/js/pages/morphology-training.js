import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { MORPHEME_TYPES, morphemeLabel } from '../components/morphology-types.js';

const DEFAULT_TYPE = 'root';

function buildSegments(word, boundaries, typeByStart) {
  const segments = [];
  let start = 0;
  for (let i = 1; i < word.length; i += 1) {
    if (boundaries[i - 1]) {
      segments.push({ text: word.slice(start, i), start, type: typeByStart[start] || DEFAULT_TYPE });
      start = i;
    }
  }
  segments.push({ text: word.slice(start), start, type: typeByStart[start] || DEFAULT_TYPE });
  return segments;
}

function resultMorphemes(morphemes) {
  return h('div', { className: 'morph-result-word' },
    (morphemes || []).map((item) => h('span', { className: `morph-chip morph-chip-${item.type}` },
      h('span', { className: 'morph-chip-text' }, item.text),
      h('span', { className: 'morph-chip-type' }, morphemeLabel(item.type)),
    )),
  );
}

export async function renderMorphologyTrainingPage(root) {
  const state = {
    mode: 'boundary', word: '', boundaries: [], typeByStart: { 0: DEFAULT_TYPE },
    fields: [{ text: '', type: DEFAULT_TYPE }], loadingTask: true, checking: false,
    error: '', result: null, seen: [],
  };
  const host = h('div', { className: 'container training-page' });
  root.appendChild(host);

  try {
    const saved = JSON.parse(localStorage.getItem('morphologySeenWords') || '[]');
    if (Array.isArray(saved)) state.seen = saved.filter((item) => typeof item === 'string' && item);
  } catch (_) { state.seen = []; }

  function resetAnswer(nextWord) {
    state.boundaries = Array(Math.max((nextWord || '').length - 1, 0)).fill(false);
    state.typeByStart = { 0: DEFAULT_TYPE };
    state.fields = [{ text: '', type: DEFAULT_TYPE }];
    state.result = null;
    state.error = '';
  }

  async function loadSettings() {
    try {
      const res = await apiFetch('/settings/structure');
      if (!res.ok) return;
      const data = await res.json();
      if (data.web_morphology_input_mode) state.mode = data.web_morphology_input_mode;
    } catch (e) {
      console.error('Failed to load morphology settings', e);
    }
  }

  async function loadTask() {
    state.loadingTask = true; state.error = ''; render();
    try {
      const res = await apiFetch('/training/morphology/task', {
        method: 'POST',
        body: { exclude_words: state.seen },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      const nextWord = data.word || '';
      state.word = nextWord;
      resetAnswer(nextWord);
      if (nextWord) {
        state.seen = [nextWord, ...state.seen.filter((item) => item !== nextWord)].slice(0, 20);
        try { localStorage.setItem('morphologySeenWords', JSON.stringify(state.seen)); } catch (_) { /* ignore */ }
      }
    } catch (e) {
      console.error('Failed to load morphology task', e);
      state.word = '';
      state.error = e.message || 'Не удалось получить задание.';
    } finally {
      state.loadingTask = false; render();
    }
  }

  function collectMorphemes() {
    if (state.mode === 'boundary') {
      return buildSegments(state.word, state.boundaries, state.typeByStart).map((seg) => ({ text: seg.text, type: seg.type }));
    }
    return state.fields.map((item) => ({ text: item.text.trim().toLowerCase(), type: item.type })).filter((item) => item.text);
  }

  async function submit() {
    if (!state.word) return;
    const morphemes = collectMorphemes();
    if (!morphemes.length) { state.error = 'Укажите хотя бы одну морфему.'; render(); return; }
    const joined = morphemes.map((item) => item.text).join('');
    if (joined.toLowerCase() !== state.word.toLowerCase()) {
      state.error = `Части «${joined}» не складываются в слово «${state.word}».`;
      render();
      return;
    }
    state.checking = true; state.error = ''; render();
    try {
      const res = await apiFetch('/training/morphology/check', {
        method: 'POST',
        body: { word: state.word, morphemes },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.result = data;
    } catch (e) {
      console.error('Failed to check morphology', e);
      state.error = e.message || 'Не удалось проверить ответ.';
    } finally {
      state.checking = false; render();
    }
  }

  function render() {
    const segments = buildSegments(state.word, state.boundaries, state.typeByStart);
    const fieldsJoined = state.fields.map((item) => item.text).join('');
    const selectEl = (value, onChange) => h('select', { onchange: onChange },
      MORPHEME_TYPES.map((type) => h('option', { value: type.id, selected: type.id === value }, type.label)),
    );

    let body;
    if (state.loadingTask) {
      body = h('p', null, 'Генерация слова…');
    } else if (state.word) {
      const editorOrFields = state.mode === 'boundary'
        ? [
            h('p', { className: 'settings-hint' }, 'Нажимайте на промежутки между буквами, чтобы поставить границы морфем, затем выберите тип для каждой части.'),
            h('div', { className: 'morph-word-editor' },
              state.word.split('').map((ch, i) => [
                h('span', { className: 'morph-char' }, ch),
                i < state.word.length - 1 ? h('button', {
                  type: 'button',
                  className: `morph-gap${state.boundaries[i] ? ' active' : ''}`,
                  title: 'Поставить или убрать границу морфемы',
                  onclick: () => {
                    state.boundaries[i] = !state.boundaries[i];
                    state.result = null;
                    render();
                  },
                }, state.boundaries[i] ? '│' : '') : null,
              ]),
            ),
            h('div', { className: 'morph-segments' },
              segments.map((seg) => h('div', { className: 'morph-segment' },
                h('span', { className: 'morph-segment-text' }, seg.text),
                selectEl(seg.type, (e) => {
                  state.typeByStart = { ...state.typeByStart, [seg.start]: e.target.value };
                  state.result = null;
                  render();
                }),
              )),
            ),
          ]
        : h('div', { className: 'morph-fields' },
            h('p', { className: 'settings-hint' }, 'Введите части слова по порядку (без пробелов), чтобы они складывались в исходное слово.'),
            state.fields.map((item, idx) => h('div', { className: 'morph-field-row' },
              h('input', {
                type: 'text', value: item.text, placeholder: 'часть слова',
                oninput: (e) => { state.fields[idx].text = e.target.value; state.result = null; },
              }),
              selectEl(item.type, (e) => {
                state.fields[idx].type = e.target.value; state.result = null; render();
              }),
              h('button', {
                type: 'button', className: 'tile-action delete', disabled: state.fields.length <= 1, title: 'Удалить морфему',
                onclick: () => { state.fields.splice(idx, 1); render(); },
              }, '✕'),
            )),
            h('button', {
              type: 'button', className: 'nav-button secondary',
              onclick: () => { state.fields.push({ text: '', type: DEFAULT_TYPE }); render(); },
            }, '+ Морфема'),
            h('p', { className: 'morph-preview' }, 'Слово из частей: ', h('strong', null, fieldsJoined || '—')),
          );

      const resultEl = state.result ? h('div', { className: 'morph-result' },
        h('h4', { className: 'settings-subtitle' }, 'Верный разбор'),
        resultMorphemes(state.result.correct_morphemes),
        h('div', { className: 'morph-metrics' },
          h('span', { className: 'morph-metric' }, 'Правильность: ', h('strong', null, `${state.result.percent}%`)),
          h('span', { className: 'morph-metric' }, 'Оценка: ', h('strong', null, `${state.result.grade} / 5`)),
        ),
        state.result.feedback ? h('p', { className: 'morph-feedback' }, state.result.feedback) : null,
      ) : null;

      body = h('div', null,
        h('div', { className: 'morph-task-word' }, h('span', { className: 'settings-label' }, 'Слово:'), h('strong', null, state.word)),
        editorOrFields,
        h('div', { className: 'morph-actions' },
          h('button', { type: 'button', className: 'nav-button', disabled: state.checking || !!state.result, onclick: submit }, state.checking ? 'Проверка…' : 'Проверить'),
          h('button', { type: 'button', className: 'nav-button secondary', disabled: state.loadingTask || state.checking, onclick: loadTask }, 'Новое слово'),
        ),
        resultEl,
      );
    } else {
      body = h('button', { type: 'button', className: 'nav-button', onclick: loadTask }, 'Попробовать снова');
    }

    mount(host,
      h('div', { className: 'training-header' },
        h('h2', null, 'Морфология'),
        h('a', { href: '/training', className: 'nav-link' }, '← К тренировкам'),
      ),
      h('div', { className: 'settings-section morphology-panel' },
        h('p', { className: 'settings-hint' },
          'Разбейте слово на морфемы и укажите тип каждой части. Способ ввода можно сменить в ',
          h('a', { href: '/settings', className: 'training-link' }, 'настройках'),
          `. Текущий способ: `,
          h('strong', null, state.mode === 'boundary' ? 'границы между буквами' : 'поля с частями'),
          '.',
        ),
        state.error ? h('div', { className: 'error' }, state.error) : null,
        body,
      ),
    );
  }

  render();
  await loadSettings().then(() => { render(); });
  await loadTask();
}
