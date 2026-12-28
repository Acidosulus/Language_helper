import { h, mount, clear, fragment } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { createSentenceStructure } from '../components/sentence-structure.js';
import {
  renderSentenceText, getStudyWordsForParagraph, getStudyWordsForText, renderExplanation, wrapWordsForGlow,
} from './book-reader-utils.js';
export async function renderBookReaderPage(root, params) {
  const idBook = params.id_book;
  const state = {
    bookMeta: null, startParagraph: null, paragraphs: [], loading: true, error: null, saving: false,
    studyMap: {}, audioUrl: null, playerVisible: false, isPlaying: false, isPaused: false, ttsLoading: false,
    llmVisible: false, llmLoading: false, llmResult: null, llmElapsedMs: 0, llmError: null, llmStartTs: null,
    structureDisplay: 'off', structureAnalysis: 'off', structureChunks: false,
    clickSelect: false, readingSparkles: false, readingHover: false, clickUnderline: false, clickTts: false,
    studyWordsAfterParagraph: false, russianDialogues: false,
    sparkleCount: 2, sparkleInterval: 5, sparkleDuration: 1.6, sparkleBrightness: 100,
    hoverDuration: 0.45, hoverBrightness: 100, underlinedId: null,
    contentWidth: (() => { const v = parseFloat(localStorage.getItem('readerContentWidth')); return Number.isFinite(v) ? v : 1200; })(),
    fontSize: (() => { const v = parseFloat(localStorage.getItem('readerFontSize')); return Number.isFinite(v) ? v : 1; })(),
    structures: {}, structuresLoading: false, popup: null,
    translations: {}, phraseTranslations: {}, phraseLoading: {},
    syllables: {}, dictionary: null, dictionaryLookups: {},
    dictionarySaving: {}, dictionarySaved: {}, dictionaryErrors: {},
  };

  const container = h('div', { className: 'container mt-4', style: { maxWidth: '100%' } });
  root.appendChild(container);
  const llmHost = h('div');
  const popupHost = h('div');
  document.body.appendChild(llmHost);
  document.body.appendChild(popupHost);
  const audioEl = h('audio', { style: { display: 'none' } });
  const playerHost = h('div');

  let llmTimer = null;
  let sparkleCleanup = null;
  let mainPrevMaxWidth = null;
  const mainEl = document.querySelector('main');

  function cleanupAudioUrl() {
    if (state.audioUrl) URL.revokeObjectURL(state.audioUrl);
    state.audioUrl = null;
  }

  function renderPlayer() {
    if (!state.playerVisible) { mount(playerHost); return; }
    mount(playerHost,
      h('div', { className: 'shadow bg-light border-top', style: { position: 'fixed', left: 0, right: 0, bottom: 0, zIndex: 1050 } },
        h('div', { className: 'container py-2 d-flex align-items-center justify-content-between' },
          h('div', { className: 'd-flex align-items-center gap-2' },
            h('strong', { className: 'me-2', style: { color: '#adb5bd' } }, 'Воспроизведение'),
            state.ttsLoading ? h('span', { className: 'text-muted', style: { color: '#ced4da' } }, 'Загрузка аудио…') : null,
          ),
          h('div', { className: 'btn-group' },
            h('button', { className: 'btn btn-outline-danger btn-sm', title: 'Стоп', onclick: stopAudio }, '⏹️'),
            h('button', { className: 'btn btn-outline-secondary btn-sm', title: 'Пауза', disabled: !state.isPlaying, onclick: pauseAudio }, '⏸️'),
            h('button', { className: 'btn btn-outline-primary btn-sm', title: 'Продолжить', disabled: !state.isPaused, onclick: resumeAudio }, '▶️'),
          ),
        ),
      ),
    );
  }

  function stopAudio() {
    try { audioEl.pause(); audioEl.currentTime = 0; } catch (_) { /* ignore */ }
    state.isPlaying = false; state.isPaused = false; state.playerVisible = false;
    cleanupAudioUrl(); renderPlayer();
  }

  function pauseAudio() {
    try { audioEl.pause(); state.isPaused = true; state.isPlaying = false; } catch (_) { /* ignore */ }
    renderPlayer();
  }

  async function resumeAudio() {
    try { await audioEl.play(); state.isPaused = false; state.isPlaying = true; } catch (_) { /* ignore */ }
    renderPlayer();
  }

  async function playSentenceTTS(text) {
    if (!text) return;
    state.ttsLoading = true; state.playerVisible = true; state.isPlaying = false; state.isPaused = false;
    renderPlayer();
    try {
      const res = await apiFetch('/text_to_speech', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', accept: 'audio/mpeg' },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error(`TTS failed: ${res.status} ${await res.text()}`);
      const blob = await res.blob();
      const playable = blob.type ? blob : new Blob([blob], { type: 'audio/mpeg' });
      const url = URL.createObjectURL(playable);
      cleanupAudioUrl();
      state.audioUrl = url;
      audioEl.src = url;
      audioEl.onended = () => {
        state.isPlaying = false; state.isPaused = false; state.playerVisible = false;
        cleanupAudioUrl(); renderPlayer();
      };
      await audioEl.play();
      state.isPlaying = true; state.isPaused = false;
    } catch (e) {
      console.error(e); state.playerVisible = false; alert('Не удалось выполнить озвучку.');
    } finally {
      state.ttsLoading = false; renderPlayer(); renderPage(); renderPopup();
    }
  }

  async function fetchParagraph(idParagraph) {
    const res = await apiFetch(`/book/paragraph?id_book=${idBook}&id_paragraph=${idParagraph}`);
    if (!res.ok) throw new Error(`Failed to load paragraph ${idParagraph}`);
    const data = await res.json();
    const sorted = Array.isArray(data) ? [...data].sort((a, b) => (a.id_sentence || 0) - (b.id_sentence || 0)) : [];
    return { id_paragraph: Number(idParagraph), sentences: sorted };
  }

  async function loadWindow() {
    if (!state.bookMeta || state.startParagraph == null) return;
    state.loading = true; state.error = null; renderPage();
    try {
      const start = Math.max(state.bookMeta.Min_Paragraph_Number, state.startParagraph);
      const endExclusive = Math.min(start + 5, state.bookMeta.Max_Paragraph_Number + 1);
      const results = [];
      for (let pid = start; pid < endExclusive; pid += 1) {
        // eslint-disable-next-line no-await-in-loop
        results.push(await fetchParagraph(pid));
      }
      state.paragraphs = results;
      loadStructures();
      fetchStudyWords();
    } catch (e) {
      console.error(e); state.error = e.message;
    } finally {
      state.loading = false; renderPage();
    }
  }

  async function loadStructures() {
    if (!state.paragraphs || !state.paragraphs.length) { state.structures = {}; return; }
    state.structuresLoading = true; renderPage();
    const map = {};
    let serverDisplay = null, serverAnalysis = null, serverChunks = null;
    try {
      for (const p of state.paragraphs) {
        // eslint-disable-next-line no-await-in-loop
        const res = await apiFetch('/book/paragraph/structures', {
          method: 'POST',
          body: { id_book: Number(idBook), id_paragraph: p.id_paragraph },
        });
        if (!res.ok) continue;
        // eslint-disable-next-line no-await-in-loop
        const data = await res.json();
        if (serverDisplay == null && data.display) serverDisplay = data.display;
        if (serverAnalysis == null && data.analysis) serverAnalysis = data.analysis;
        if (serverChunks == null && typeof data.chunks === 'boolean') serverChunks = data.chunks;
        if (typeof data.click_select === 'boolean') state.clickSelect = data.click_select;
        if (typeof data.reading_sparkles === 'boolean') state.readingSparkles = data.reading_sparkles;
        else if (typeof data.reading_effects === 'boolean') state.readingSparkles = data.reading_effects;
        if (typeof data.reading_hover === 'boolean') state.readingHover = data.reading_hover;
        else if (typeof data.reading_effects === 'boolean') state.readingHover = data.reading_effects;
        if (typeof data.click_underline === 'boolean') state.clickUnderline = data.click_underline;
        if (typeof data.click_tts === 'boolean') state.clickTts = data.click_tts;

        if (typeof data.study_words_after_paragraph === 'boolean') state.studyWordsAfterParagraph = data.study_words_after_paragraph;
        if (typeof data.russian_dialogues === 'boolean') state.russianDialogues = data.russian_dialogues;
        if ('dictionary' in data) state.dictionary = data.dictionary || null;
        if (typeof data.sparkle_count === 'number') state.sparkleCount = data.sparkle_count;
        if (typeof data.sparkle_interval === 'number') state.sparkleInterval = data.sparkle_interval;
        if (typeof data.sparkle_duration === 'number') state.sparkleDuration = data.sparkle_duration;
        if (typeof data.sparkle_brightness === 'number') state.sparkleBrightness = data.sparkle_brightness;
        if (typeof data.hover_duration === 'number') state.hoverDuration = data.hover_duration;
        if (typeof data.hover_brightness === 'number') state.hoverBrightness = data.hover_brightness;
        Object.entries(data.structures || {}).forEach(([key, value]) => { map[Number(key)] = value; });
      }
      if (serverDisplay != null) state.structureDisplay = serverDisplay;
      if (serverAnalysis != null) state.structureAnalysis = serverAnalysis;
      if (serverChunks != null) state.structureChunks = serverChunks;
      state.structures = map;
      applyEffectVars();
      setupSparkles();
    } catch (e) {
      console.warn('Failed to load structures', e);
    } finally {
      state.structuresLoading = false; renderPage();
    }
  }

  async function fetchStudyWords() {
    try {
      if (!state.paragraphs || !state.paragraphs.length) { state.studyMap = {}; renderPage(); return; }
      const text = state.paragraphs.flatMap((p) => (p.sentences || []).map((s) => s.sentence || '')).join(' ').slice(0, 200000);
      if (!text.trim()) { state.studyMap = {}; renderPage(); return; }
      const res = await apiFetch('/syllables/in_text', { method: 'POST', body: { text } });
      if (!res.ok) { state.studyMap = {}; renderPage(); return; }
      const list = await res.json();
      const map = {};
      (list || []).forEach((it) => {
        if (it && it.word) map[String(it.word).toLowerCase()] = {
          syllable_id: it.syllable_id, word: it.word, transcription: it.transcription, translations: it.translations,
        };
      });
      state.studyMap = map;
      renderPage();
    } catch (e) {
      console.warn('syllables/in_text error', e); state.studyMap = {}; renderPage();
    }
  }

  function applyEffectVars() {
    const s = document.documentElement.style;
    const sparkleScale = Math.max(10, Math.min(100, state.sparkleBrightness)) / 100;
    const hoverScale = Math.max(10, Math.min(100, state.hoverBrightness)) / 100;
    s.setProperty('--sparkle-a1', (0.95 * sparkleScale).toFixed(3));
    s.setProperty('--sparkle-a2', (0.5 * sparkleScale).toFixed(3));
    s.setProperty('--sparkle-duration', `${state.sparkleDuration}s`);
    s.setProperty('--hover-a1', (0.55 * hoverScale).toFixed(3));
    s.setProperty('--hover-a2', (0.35 * hoverScale).toFixed(3));
    s.setProperty('--hover-duration', `${state.hoverDuration}s`);
  }

  function setupSparkles() {
    if (sparkleCleanup) { sparkleCleanup(); sparkleCleanup = null; }
    if (!state.readingSparkles || !state.paragraphs.length) return;
    const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduceMotion) return;
    let alive = true;
    const timeouts = new Set();
    const later = (fn, ms) => {
      const id = window.setTimeout(() => { timeouts.delete(id); if (alive) fn(); }, ms);
      timeouts.add(id);
    };
    const flashWord = () => {
      const words = document.querySelectorAll('.reading-area .reading-word');
      if (!words.length) return;
      const el = words[Math.floor(Math.random() * words.length)];
      if (!el || el.classList.contains('reader-sparkle')) return;
      el.classList.add('reader-sparkle');
      later(() => el.classList.remove('reader-sparkle'), Math.max(200, state.sparkleDuration * 1000));
    };
    const base = Math.max(0.5, state.sparkleInterval) * 1000;
    const schedule = () => {
      if (!alive) return;
      const count = Math.max(1, Math.round(state.sparkleCount));
      const spread = base * 0.8;
      const slot = spread / count;
      for (let i = 0; i < count; i += 1) later(flashWord, slot * i + Math.random() * slot);
      later(schedule, base * (0.8 + Math.random() * 0.4));
    };
    later(schedule, base * (0.3 + Math.random() * 0.7));
    sparkleCleanup = () => { alive = false; timeouts.forEach((id) => window.clearTimeout(id)); timeouts.clear(); };
  }

  async function openTranslation(sentence) {
    const id = sentence.id_sentence;
    const cached = state.translations[id];
    state.popup = {
      type: 'translation', sentenceId: id, text: sentence.sentence,
      loading: !cached, translation: cached || null, error: null,
    };
    const cachedPhrases = state.phraseTranslations[id];
    const hasPhrases = cachedPhrases && Object.keys(cachedPhrases).length > 0;
    if (state.structureAnalysis === 'table_full' && !hasPhrases) {
      const structure = state.structures[id];
      const phrases = (structure?.phrases || []).map((item) => (item.text || '').trim()).filter(Boolean);
      if (phrases.length) {
        state.phraseLoading = { ...state.phraseLoading, [id]: true };
        renderPopup();
        apiFetch('/book/sentence/phrase-translations', {
          method: 'POST', body: { id_sentence: id, phrases },
        }).then((res) => (res.ok ? res.json() : null)).then((data) => {
          const tr = data?.translations;
          if (tr && Object.keys(tr).length) state.phraseTranslations = { ...state.phraseTranslations, [id]: tr };
        }).catch((e) => console.warn('phrase translations failed', e)).finally(() => {
          state.phraseLoading = { ...state.phraseLoading, [id]: false };
          renderPopup();
        });
      }
    }
    renderPopup();
    if (cached) return;
    try {
      const res = await apiFetch('/book/sentence/translation', { method: 'POST', body: { id_sentence: id } });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.translations = { ...state.translations, [id]: data.translation };
      if (state.popup && state.popup.sentenceId === id && state.popup.type === 'translation') {
        state.popup = { ...state.popup, loading: false, translation: data.translation, error: null };
      }
      renderPopup();
    } catch (e) {
      console.error('translation failed', e);
      if (state.popup && state.popup.sentenceId === id && state.popup.type === 'translation') {
        state.popup = { ...state.popup, loading: false, error: 'Не удалось получить перевод.' };
      }
      renderPopup();
    }
  }

  function closeLlm() {
    state.llmVisible = false; state.llmStartTs = null; stopLlmTimer(); renderLlm();
  }

  function renderLlm() {
    if (!state.llmVisible) { mount(llmHost); return; }
    const timerSpan = h('span', { className: 'opacity-75', style: { fontSize: '0.9em', color: '#ced4da' } },
      `Время: ${(state.llmElapsedMs / 1000).toFixed(2)} с`);
    mount(llmHost,
      h('div', { className: 'llm-backdrop', onclick: closeLlm },
        h('div', {
          className: 'shadow border-top',
          style: {
            position: 'fixed', left: 0, right: 0, bottom: 0, zIndex: 200000,
            maxHeight: '40vh', overflowY: 'auto', backgroundColor: '#121212', color: '#f8f9fa', borderTopColor: '#343a40',
          },
          onclick: (event) => event.stopPropagation(),
        },
          h('div', { className: 'container py-2', style: { textAlign: 'left', fontSize: `${state.fontSize}rem` } },
            h('div', { className: 'd-flex justify-content-between align-items-center mb-2' },
              h('div', { className: 'd-flex align-items-center gap-2' },
                h('strong', { style: { color: '#e9ecef' } }, 'Объяснение LLM'),
                timerSpan,
              ),
              h('button', {
                className: 'btn btn-sm btn-outline-light', 'aria-label': 'Закрыть',
                onclick: (event) => { event.stopPropagation(); closeLlm(); },
              }, '✖'),
            ),
            state.llmLoading ? h('div', { className: 'opacity-75', style: { color: '#ced4da' } }, 'Запрос к модели…') : null,
            state.llmError ? h('div', { className: 'alert alert-danger py-1 mb-2' }, state.llmError) : null,
            state.llmResult ? h('div', { className: 'llm-result llm-panel llm-explanation' }, renderExplanation(state.llmResult)) : null,
          ),
        ),
      ),
    );
    llmHost._timerSpan = timerSpan;
  }

  function stopLlmTimer() { if (llmTimer) { clearInterval(llmTimer); llmTimer = null; } }

  async function analyzeSentence(sentence) {
    if (!sentence || sentence.id_sentence == null) return;
    state.llmLoading = true; state.llmVisible = true; state.llmResult = null; state.llmError = null;
    const t0 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
    state.llmStartTs = t0; state.llmElapsedMs = 0;
    stopLlmTimer();
    llmTimer = setInterval(() => {
      const now = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
      state.llmElapsedMs = Math.max(0, now - t0);
      const span = llmHost._timerSpan;
      if (span) span.textContent = `Время: ${(state.llmElapsedMs / 1000).toFixed(2)} с`;
    }, 200);
    renderLlm();
    try {
      const res = await apiFetch('/book/sentence/explain', {
        method: 'POST',
        headers: { accept: 'application/json' },
        body: { id_sentence: sentence.id_sentence },
      });
      if (!res.ok) throw new Error(`explain failed: ${res.status} ${await res.text()}`);
      const data = await res.json();
      state.llmResult = data.explanation || '';
    } catch (e) {
      console.error(e); state.llmError = 'Не удалось получить объяснение от LLM.';
    } finally {
      const t1 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
      state.llmElapsedMs = Math.max(0, t1 - t0);
      state.llmStartTs = null; stopLlmTimer(); state.llmLoading = false;
      renderLlm(); renderPage();
    }
  }

  function closePopup() {
    const current = state.popup;
    if (current && current.type === 'dictionary' && current.returnPopup) {
      state.popup = current.returnPopup;
    } else {
      state.popup = null;
    }
    renderPopup();
  }

  function renderStudyWordsBlock(words) {
    if (!words || !words.length) return null;
    return h('div', { className: 'study-words-after-paragraph' },
      h('div', { className: 'study-words-after-list' },
        words.map((word) => {
          const primary = firstTranslationLine(word.translations);
          const canOpen = word.syllable_id != null;
          const wordEl = canOpen
            ? h('a', {
                href: `/syllables/${encodeURIComponent(word.syllable_id)}`,
                className: 'study-word-link',
                onclick: (event) => { event.preventDefault(); openSyllablePopup(word); },
              }, word.word)
            : h('strong', null, word.word);
          return h('span', { className: 'study-words-after-item' },
            wordEl,
            word.transcription ? h('span', { className: 'study-word-transcription' }, ` [${word.transcription}]`) : null,
            primary ? h('span', { className: 'study-word-translation' }, ` — ${primary}`) : null,
          );
        }),
      ),
    );
  }

  const firstTranslationLine = (translations) => {
    const text = String(translations || '').trim();
    if (!text) return '';
    return (text.split(/\r?\n/)[0] || '').trim();
  };

  async function openSyllablePopup(wordInfo) {
    const id = wordInfo && wordInfo.syllable_id;
    if (id == null) return;
    const cached = state.syllables[id];
    state.popup = {
      type: 'syllable', syllableId: id, word: wordInfo.word,
      transcription: wordInfo.transcription, translations: wordInfo.translations,
      loading: !cached, data: cached || null, error: null,
    };
    renderPopup();
    if (cached) return;
    try {
      const res = await apiFetch(`/syllable?syllable_id=${encodeURIComponent(id)}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.syllables = { ...state.syllables, [id]: data };
      if (state.popup && state.popup.type === 'syllable' && state.popup.syllableId === id) {
        state.popup = { ...state.popup, loading: false, data, error: null };
      }
    } catch (e) {
      console.error('syllable load failed', e);
      if (state.popup && state.popup.type === 'syllable' && state.popup.syllableId === id) {
        state.popup = { ...state.popup, loading: false, error: 'Не удалось загрузить слово.' };
      }
    }
    renderPopup();
  }

  function renderSyllablePopup(popup) {
    const data = popup.data || {};
    const word = data.word || popup.word || '';
    const transcription = data.transcription || popup.transcription || '';
    const translations = data.translations ?? popup.translations ?? '';
    const paragraphs = Array.isArray(data.paragraphs) ? data.paragraphs : [];
    const translationLines = String(translations || '').split(/\r?\n/).filter((line) => line.trim());

    const body = popup.loading
      ? h('div', { className: 'reader-modal-empty' }, 'Загружаем…')
      : popup.error
        ? h('div', { className: 'alert alert-danger py-1 mb-0' }, popup.error)
        : fragment(
          transcription ? h('div', { className: 'reader-modal-syllable-transcription' }, `[${transcription}]`) : null,
          translationLines.length
            ? h('div', { className: 'reader-modal-syllable-translations' }, translationLines.map((line) => h('p', { className: 'mb-1' }, line)))
            : null,
          paragraphs.length ? h('div', { className: 'reader-modal-syllable-examples' },
            h('div', { className: 'reader-modal-syllable-examples-title' }, 'Примеры'),
            paragraphs.map((item) => h('div', { className: 'reader-modal-syllable-example' },
              h('p', { className: 'mb-1' }, item.example || ''),
              item.translate ? h('p', { className: 'mb-1 reader-modal-syllable-example-translate' }, item.translate) : null,
            )),
          ) : null,
        );

    mount(popupHost,
      h('div', { className: 'reader-modal-backdrop', onclick: closePopup },
        h('div', { className: 'reader-modal', style: { fontSize: `${state.fontSize}rem` }, onclick: closePopup },
          h('div', { className: 'reader-modal-head' },
            h('strong', null, word || 'Слово'),
            h('div', { className: 'reader-modal-actions' },
              h('a', {
                href: `/syllables/${encodeURIComponent(popup.syllableId)}`,
                className: 'btn btn-sm btn-outline-light reader-modal-close',
                title: 'Открыть страницу слова',
              }, '↗'),
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-light reader-modal-close', 'aria-label': 'Закрыть',
                onclick: (event) => { event.stopPropagation(); closePopup(); },
              }, '✖'),
            ),
          ),
          body,
        ),
      ),
    );
  }

  const DICTIONARY_POS_LABELS = {
    noun: 'сущ.', verb: 'глаг.', adj: 'прил.', adv: 'нареч.', pron: 'мест.',
    prep: 'предлог', det: 'определитель', num: 'числит.', conj: 'союз', intj: 'межд.', other: 'проч.',
  };

  function extractWordToken(raw) {
    let value = String(raw || '').trim().replace(/[’‘`]/g, "'");
    value = value.replace(/^[^A-Za-z0-9'-]+|[^A-Za-z0-9'-]+$/g, '');
    value = value.replace(/^['-]+|['-]+$/g, '');
    return value;
  }

  async function openDictionaryPopup(rawWord) {
    const word = extractWordToken(rawWord);
    const dictionary = state.dictionary;
    if (!word || !dictionary) return;
    const lookupKey = `${dictionary.slug}:${word.toLowerCase()}`;
    const cached = state.dictionaryLookups[lookupKey];
    const returnPopup = state.popup && state.popup.type === 'translation' ? state.popup : null;
    state.popup = {
      type: 'dictionary', word, dictionary, lookupKey, returnPopup,
      loading: !cached, data: cached || null, error: null,
    };
    renderPopup();
    if (cached) return;
    try {
      const res = await apiFetch(`/dictionary/lookup?word=${encodeURIComponent(word)}&dictionary=${encodeURIComponent(dictionary.slug)}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.dictionaryLookups = { ...state.dictionaryLookups, [lookupKey]: data };
      if (state.popup && state.popup.type === 'dictionary' && state.popup.lookupKey === lookupKey) {
        state.popup = { ...state.popup, loading: false, data, error: null };
      }
    } catch (e) {
      console.error('dictionary lookup failed', e);
      if (state.popup && state.popup.type === 'dictionary' && state.popup.lookupKey === lookupKey) {
        state.popup = { ...state.popup, loading: false, error: 'Не удалось загрузить словарную статью.' };
      }
    }
    renderPopup();
  }

  async function addDictionaryWord(popup) {
    const lookupKey = popup.lookupKey;
    if (!lookupKey || state.dictionarySaving[lookupKey] || state.dictionarySaved[lookupKey]) return;
    state.dictionarySaving = { ...state.dictionarySaving, [lookupKey]: true };
    state.dictionaryErrors = { ...state.dictionaryErrors, [lookupKey]: '' };
    renderPopup();
    try {
      const res = await apiFetch('/dictionary/add-syllable', {
        method: 'POST',
        body: { word: popup.word, dictionary: popup.dictionary?.slug },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.dictionarySaved = { ...state.dictionarySaved, [lookupKey]: true };
      if (data && data.syllable_id != null) {
        const info = {
          syllable_id: data.syllable_id,
          word: data.word,
          transcription: data.transcription,
          translations: data.translations,
        };
        const keys = new Set(
          [data.word, popup.word].filter(Boolean).map((value) => String(value).toLowerCase()),
        );
        const studyMap = { ...state.studyMap };
        keys.forEach((key) => { studyMap[key] = info; });
        state.studyMap = studyMap;
        renderPage();
      }
    } catch (e) {
      console.error('add syllable failed', e);
      state.dictionaryErrors = {
        ...state.dictionaryErrors,
        [lookupKey]: e.message || 'Не удалось добавить слово на запоминание.',
      };
    } finally {
      state.dictionarySaving = { ...state.dictionarySaving, [lookupKey]: false };
      renderPopup();
    }
  }

  function renderDictionaryEntry(entry) {
    const senses = Array.isArray(entry.senses) ? entry.senses : [];
    const posLabel = DICTIONARY_POS_LABELS[entry.pos] || entry.pos || '';
    const mainIpa = entry.ipa || entry.ipa_uk || entry.ipa_us || '';
    const ipaVariants = [];
    if (entry.ipa_uk && entry.ipa_uk !== mainIpa) ipaVariants.push(`BrE ${entry.ipa_uk}`);
    if (entry.ipa_us && entry.ipa_us !== mainIpa) ipaVariants.push(`AmE ${entry.ipa_us}`);
    return h('section', { className: 'dictionary-entry' },
      h('div', { className: 'dictionary-entry-head' },
        h('strong', { className: 'dictionary-word' }, entry.lemma || ''),
        posLabel ? h('span', { className: 'dictionary-pos' }, posLabel) : null,
        entry.freq_rank != null ? h('span', { className: 'dictionary-meta-chip dictionary-freq-rank', title: 'Частотный рейтинг' }, `#${entry.freq_rank}`) : null,
        entry.primary_sense ? h('span', { className: 'dictionary-meta-chip dictionary-primary-sense' }, 'основное значение') : null,
      ),
      mainIpa
        ? h('div', { className: 'dictionary-ipa' },
            mainIpa,
            ipaVariants.length ? h('span', { className: 'dictionary-ipa-variants' }, ` · ${ipaVariants.join(' · ')}`) : null,
          )
        : null,
      senses.length
        ? h('ol', { className: 'dictionary-senses' }, senses.map((sense) => h('li', null, sense.translation)))
        : null,
      entry.sound_note
        ? h('div', { className: 'dictionary-note' },
            h('span', { className: 'dictionary-note-label' }, 'Произношение: '), entry.sound_note,
          )
        : null,
      entry.example
        ? h('div', { className: 'dictionary-example' },
            h('div', { className: 'dictionary-note-label' }, 'Пример'),
            h('p', { className: 'mb-1 dictionary-example-text' }, entry.example),
            entry.example_translation ? h('p', { className: 'mb-1 dictionary-example-translation' }, entry.example_translation) : null,
          )
        : null,
    );
  }

  function renderDictionaryPopup(popup) {
    const data = popup.data || {};
    const entries = Array.isArray(data.entries) ? data.entries : [];
    const dictionary = data.dictionary || popup.dictionary || {};
    const requestedWord = data.word || popup.word || '';
    const primaryEntry = entries[0] || null;
    const titleWord = primaryEntry?.lemma || requestedWord;
    const ttsText = primaryEntry?.lemma || requestedWord;
    const matchedForms = Array.isArray(data.matched_forms) ? data.matched_forms : [];
    const lookupKey = popup.lookupKey || '';
    const savingSyllable = !!state.dictionarySaving[lookupKey];
    const savedSyllable = !!state.dictionarySaved[lookupKey];
    const syllableError = state.dictionaryErrors[lookupKey] || '';
    const addSyllableAction = entries.length
      ? h('div', { className: 'dictionary-actions' },
          h('button', {
            type: 'button', className: 'btn btn-sm btn-primary',
            disabled: savingSyllable || savedSyllable,
            title: 'Создать слово на запоминании из этой словарной статьи',
            onclick: (event) => { event.stopPropagation(); addDictionaryWord(popup); },
          }, savedSyllable ? '✓ Добавлено на запоминание' : savingSyllable ? 'Сохраняем…' : '➕ Создать слово на запоминании'),
          syllableError ? h('div', { className: 'dictionary-add-error' }, syllableError) : null,
        )
      : null;
    const body = popup.loading
      ? h('div', { className: 'reader-modal-empty' }, 'Загружаем…')
      : popup.error
        ? h('div', { className: 'alert alert-danger py-1 mb-0' }, popup.error)
        : entries.length
          ? fragment(
              matchedForms.length
                ? h('div', { className: 'dictionary-forms' },
                    'Форма слова: ',
                    matchedForms.map((form) => `${form.form}${form.tags ? ` (${form.tags})` : ''}`).join('; '),
                  )
                : null,
              entries.map((entry) => renderDictionaryEntry(entry)),
            )
          : h('div', { className: 'reader-modal-empty' }, `В словаре нет статьи для «${requestedWord}».`);

    mount(popupHost,
      h('div', { className: 'reader-modal-backdrop', onclick: closePopup },
        h('div', {
          className: 'reader-modal reader-modal-dictionary',
          style: { fontSize: `${state.fontSize}rem` },
          onclick: (event) => { event.stopPropagation(); closePopup(); },
        },
          h('div', { className: 'reader-modal-head' },
            h('strong', null, titleWord || 'Слово'),
            h('div', { className: 'reader-modal-actions' },
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-light',
                disabled: state.ttsLoading, title: 'Озвучить слово', 'aria-label': 'Озвучить слово',
                onclick: (event) => { event.stopPropagation(); if (!state.ttsLoading) playSentenceTTS(ttsText); },
              }, state.ttsLoading ? '…' : '🔊 Озвучить'),
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-light reader-modal-close', 'aria-label': 'Закрыть',
                onclick: (event) => { event.stopPropagation(); closePopup(); },
              }, '✖'),
            ),
          ),
          dictionary.label ? h('div', { className: 'dictionary-source' }, dictionary.label) : null,
          addSyllableAction,
          body,
        ),
      ),
    );
  }

  function renderPopup() {
    const popup = state.popup;
    if (!popup) { mount(popupHost); return; }
    if (popup.type === 'syllable') { renderSyllablePopup(popup); return; }
    if (popup.type === 'dictionary') { renderDictionaryPopup(popup); return; }
    const popupStructure = state.structures[popup.sentenceId] || popup.structure || null;
    const popupDecorate = Boolean(popupStructure) && (state.structureDisplay !== 'off' || state.structureChunks);
    const popupPhraseMap = state.phraseTranslations[popup.sentenceId];
    const popupHasPhrases = popupPhraseMap && Object.keys(popupPhraseMap).length > 0;
    const popupPhraseLoading = Boolean(state.phraseLoading[popup.sentenceId]);
    const popupAnalysisStructure = popupStructure && popupPhraseMap ? {
      ...popupStructure,
      phrases: (popupStructure.phrases || []).map((item) => ({
        ...item,
        translation: popupPhraseMap[(item.text || '').trim()] || item.translation || '',
      })),
    } : popupStructure;

    const handlePopupWordClick = (e) => {
      if (!state.popup || state.popup.type !== 'translation') return;
      const wordEl = e.target && e.target.closest ? e.target.closest('.reading-word, .study-word') : null;
      if (!wordEl) return;
      const word = extractWordToken(wordEl.textContent);
      if (!word || !state.dictionary) return;
      e.stopPropagation();
      openDictionaryPopup(word);
    };

    const structureHost = h('div', { className: 'reader-modal-structure', onclick: handlePopupWordClick },
      popupDecorate
        ? createSentenceStructure({ structure: popupStructure, display: state.structureDisplay, chunks: state.structureChunks, view: 'text', sparkleWords: true, studyMap: state.studyMap })
        : h('p', { className: 'reader-modal-sentence' }, renderSentenceText(popup.text, state.studyMap, { glow: true })),
    );

    const analysisHost = (state.structureAnalysis !== 'off' && popupStructure)
      ? h('div', { className: 'reader-modal-analysis' },
          state.structureAnalysis === 'table_full' && !popupHasPhrases
            ? h('div', { className: 'reader-modal-empty' }, popupPhraseLoading ? 'Перевод фраз…' : 'Не удалось перевести фразы.')
            : createSentenceStructure({ structure: popupAnalysisStructure, display: state.structureAnalysis, chunks: state.structureChunks, view: 'analysis' }),
        )
      : null;
    const studyWordsHost = renderStudyWordsBlock(getStudyWordsForText(popup.text, state.studyMap));

    mount(popupHost,
      h('div', { className: 'reader-modal-backdrop', onclick: closePopup },
        h('div', { className: 'reader-modal', style: { fontSize: `${state.fontSize}rem` }, onclick: closePopup },
          h('div', { className: 'reader-modal-head' },
            h('strong', null, 'Перевод'),
            h('div', { className: 'reader-modal-actions' },
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-light reader-modal-close', disabled: state.ttsLoading,
                title: 'Озвучить предложение', 'aria-label': 'Озвучить',
                onclick: (event) => { event.stopPropagation(); playSentenceTTS(popup.text); },
              }, state.ttsLoading ? '…' : '🔊'),
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-light reader-modal-close', disabled: state.llmLoading,
                title: 'Объяснить предложение (LLM)', 'aria-label': 'Объяснить',
                onclick: (event) => { event.stopPropagation(); const target = { id_sentence: popup.sentenceId, sentence: popup.text }; state.popup = null; renderPopup(); analyzeSentence(target); },
              }, state.llmLoading ? '…' : '🧠'),
              h('button', {
                type: 'button', className: 'btn btn-sm btn-outline-light reader-modal-close', 'aria-label': 'Закрыть',
                onclick: (event) => { event.stopPropagation(); closePopup(); },
              }, '✖'),
            ),
          ),
          structureHost,
          popup.loading
            ? h('div', { className: 'reader-modal-empty' }, 'Переводим…')
            : popup.error
              ? h('div', { className: 'alert alert-danger py-1 mb-0' }, popup.error)
              : h('p', { className: 'reader-modal-translation' }, popup.translation || '—'),
          studyWordsHost,
          analysisHost,
        ),
      ),
    );
  }

  function progressInfo() {
    if (!state.bookMeta) return { index: null, total: null, percent: null };
    const min = Number(state.bookMeta.Min_Paragraph_Number ?? 0);
    const max = Number(state.bookMeta.Max_Paragraph_Number ?? 0);
    const total = max >= min ? (max - min + 1) : 0;
    const currentAbs = state.startParagraph != null ? Number(state.startParagraph) : Number(state.bookMeta.current_paragraph ?? min);
    if (!total || currentAbs == null) return { index: null, total, percent: null };
    const index = currentAbs >= min && currentAbs <= max ? (currentAbs - min + 1) : Math.max(1, Math.min(total, currentAbs - min + 1));
    const raw = (index / total) * 100;
    return { index, total, percent: Math.max(0, Math.min(100, raw)) };
  }

  function handleSentenceClick(e) {
    try {
      const node = e.currentTarget;
      const selection = window.getSelection && window.getSelection();
      if (!node || !selection) return;
      const range = document.createRange();
      range.selectNodeContents(node);
      selection.removeAllRanges();
      selection.addRange(range);
    } catch (_) { /* ignore */ }
  }

  function handleSentenceInteraction(e, idSentence, text) {
    if (state.clickSelect) handleSentenceClick(e);
    if (state.clickUnderline && idSentence != null) {
      state.underlinedId = state.underlinedId === idSentence ? null : idSentence;
      renderPage();
    }
    if (state.clickTts && !state.ttsLoading) playSentenceTTS(text);
  }

  async function refreshBookStats() {
    try {
      const res = await apiFetch(`/book?book_id=${idBook}`);
      if (!res.ok) return;
      const data = await res.json();
      const prev = state.bookMeta || {};
      state.bookMeta = {
        ...prev,
        paragraphs_read_24h: data?.paragraphs_read_24h ?? prev.paragraphs_read_24h,
        Min_Paragraph_Number: data?.Min_Paragraph_Number ?? prev.Min_Paragraph_Number,
        Max_Paragraph_Number: data?.Max_Paragraph_Number ?? prev.Max_Paragraph_Number,
        current_paragraph: data?.current_paragraph ?? prev.current_paragraph,
      };
      renderPage();
    } catch (_) { /* ignore */ }
  }

  async function savePosition(newStart) {
    try {
      state.saving = true; renderPage();
      const res = await apiFetch('/book/paragraph', {
        method: 'POST', headers: { accept: 'application/json' },
        body: { id_book: Number(idBook), id_new_paragraph: Number(newStart) },
      });
      if (!res.ok) console.error('Failed to save position', res.status, await res.text());
      else refreshBookStats();
    } catch (e) {
      console.error('Error saving position', e);
    } finally {
      state.saving = false; renderPage();
    }
  }

  function goPrev() {
    if (!state.bookMeta || state.startParagraph == null) return;
    const newStart = Math.max(state.bookMeta.Min_Paragraph_Number, state.startParagraph - 5);
    state.startParagraph = newStart; loadWindow(); savePosition(newStart);
    try { window.scrollTo({ top: 0, behavior: 'smooth' }); } catch (_) { window.scrollTo(0, 0); }
  }

  function goNext() {
    if (!state.bookMeta || state.startParagraph == null) return;
    const newStart = Math.min(state.bookMeta.Max_Paragraph_Number, state.startParagraph + 5);
    state.startParagraph = newStart; loadWindow(); savePosition(newStart);
    try { window.scrollTo({ top: 0, behavior: 'smooth' }); } catch (_) { window.scrollTo(0, 0); }
  }

  function setContentWidth(value) {
    state.contentWidth = Math.min(2400, Math.max(600, Math.round(value)));
    try { localStorage.setItem('readerContentWidth', String(state.contentWidth)); } catch (_) { /* ignore */ }
    if (mainEl) mainEl.style.maxWidth = `${state.contentWidth}px`;
    renderPage();
  }

  function setFontSizeValue(value) {
    state.fontSize = Math.min(2, Math.max(0.8, Math.round(value * 10) / 10));
    try { localStorage.setItem('readerFontSize', String(state.fontSize)); } catch (_) { /* ignore */ }
    renderPage();
  }

  function renderPage() {
    if (state.loading && !state.bookMeta) {
      mount(container,
        h('div', { className: 'text-center' },
          h('div', { className: 'spinner-border text-primary', role: 'status' }, h('span', { className: 'visually-hidden' }, 'Loading...')),
          h('p', { className: 'mt-2' }, 'Loading book...'),
        ),
      );
      return;
    }
    if (state.error) { mount(container, h('div', { className: 'alert alert-danger' }, `Error: ${state.error}`)); return; }

    const info = progressInfo();
    const loading = state.loading;
    const atStart = !state.bookMeta || state.startParagraph == null || state.startParagraph <= state.bookMeta.Min_Paragraph_Number;
    const atEnd = !state.bookMeta || state.startParagraph == null || state.startParagraph + 5 > state.bookMeta.Max_Paragraph_Number;
    const actionButtonStyle = {
      verticalAlign: 'baseline', textDecoration: 'none', fontSize: `${state.fontSize}rem`, lineHeight: 1.5, padding: '0 0.15em',
    };
    const sizeBtn = (label, onClick, disabled, title) => h('button', {
      type: 'button', className: 'btn btn-outline-secondary', disabled, title, onclick: onClick,
    }, label);

    const header = h('div', { className: 'row align-items-center mb-3' },
      h('div', { className: 'col-auto' }, h('h2', { className: 'mb-0' }, state.bookMeta?.book_name || 'Book')),
      h('div', { className: 'col text-center' },
        info && info.total
          ? h('span', { className: 'text-warning opacity-75' },
              `${info.percent != null ? Math.round(info.percent) : 0}% · ${info.index ?? '-'} / ${info.total}${typeof state.bookMeta?.paragraphs_read_24h === 'number' ? ` · ${state.bookMeta.paragraphs_read_24h}` : ''}`)
          : h('span', { className: 'text-warning opacity-75' }, ' - % · - / -'),
      ),
      h('div', { className: 'col-auto' }, h('a', { href: '/books', className: 'btn btn-outline-secondary' }, '← Back to Books')),
    );

    const controls = h('div', { className: 'd-flex flex-wrap align-items-center gap-2 mb-3' },
      h('button', { className: 'btn btn-outline-primary', disabled: atStart || loading, onclick: goPrev }, '◀ 5'),
      h('button', { className: 'btn btn-outline-primary', disabled: atEnd || loading, onclick: goNext }, '5 ▶'),
      state.saving ? h('span', { className: 'text-muted ms-2' }, 'Saving position...') : null,
      h('span', { className: 'reader-controls-label ms-3' }, 'Поля:'),
      h('div', { className: 'btn-group btn-group-sm', role: 'group', 'aria-label': 'Внешние поля' },
        sizeBtn('−', () => setContentWidth(state.contentWidth + 80), state.contentWidth >= 2400, 'Меньше полей (шире текст)'),
        sizeBtn('+', () => setContentWidth(state.contentWidth - 80), state.contentWidth <= 600, 'Больше полей (уже текст)'),
      ),
      h('span', { className: 'reader-controls-label ms-3' }, 'Текст:'),
      h('div', { className: 'btn-group btn-group-sm', role: 'group', 'aria-label': 'Размер текста' },
        sizeBtn('−', () => setFontSizeValue(state.fontSize - 0.1), state.fontSize <= 0.8, 'Меньше текст'),
        sizeBtn('+', () => setFontSizeValue(state.fontSize + 0.1), state.fontSize >= 2, 'Больше текст'),
      ),
      state.structuresLoading ? h('span', { className: 'reader-loading-label ms-2' }, 'Разбор…') : null,
    );

    const readingArea = h('div', {
      className: `reading-area${state.readingSparkles ? ' reading-sparkles' : ''}${state.readingHover ? ' reading-hover' : ''}`,
    });

    const interactive = state.clickSelect || state.clickUnderline || state.clickTts;
    const actionBtn = (title, onclick, disabled, text) => h('button', {
      type: 'button', className: 'btn btn-link btn-sm p-0 ms-1 align-baseline',
      title, onclick, disabled, style: actionButtonStyle,
    }, text);

    state.paragraphs.forEach((p) => {
      const sentenceEls = [];
      (p.sentences || []).forEach((s, idx) => {
        const structure = state.structures[s.id_sentence];
        const decorate = Boolean(structure) && (state.structureDisplay !== 'off' || state.structureChunks);
        const sentenceText = decorate ? (structure.sentence || '') : (s.sentence || '');
        const isDialogue = state.russianDialogues && /^—/.test(sentenceText.trimStart());
        if (idx > 0) sentenceEls.push(document.createTextNode(isDialogue ? '\n' : ' '));
        const span = h('span', {
          className: state.underlinedId === s.id_sentence ? 'sentence-clicked' : undefined,
          style: { cursor: interactive ? 'pointer' : 'text', fontSize: `${state.fontSize}rem` },
          onclick: interactive ? (e) => handleSentenceInteraction(e, s.id_sentence, s.sentence) : undefined,
        },
          decorate
            ? createSentenceStructure({ structure, display: state.structureDisplay, chunks: state.structureChunks, view: 'inline', sparkleWords: state.readingSparkles || state.readingHover })
            : renderSentenceText(s.sentence, state.studyMap),
        );
        sentenceEls.push(span);
        if (!state.clickTts) sentenceEls.push(actionBtn('Озвучить предложение', () => playSentenceTTS(s.sentence), state.ttsLoading, state.ttsLoading ? '…' : '🔊'));
        sentenceEls.push(actionBtn('Перевод предложения', () => openTranslation(s), false, '🌐'));
        sentenceEls.push(actionBtn('Объяснить предложение (LLM)', () => analyzeSentence(s), state.llmLoading, state.llmLoading ? '…' : '🧠'));
      });

      readingArea.appendChild(h('div', { className: 'card mb-3' },
        h('div', { className: 'card-body' },
          h('p', { style: { whiteSpace: 'pre-wrap', textAlign: 'justify', marginBottom: '0' } }, sentenceEls),
        ),
      ));

      if (state.studyWordsAfterParagraph) {
        const block = renderStudyWordsBlock(getStudyWordsForParagraph(p, state.studyMap));
        if (block) readingArea.appendChild(block);
      }
    });

    if (!state.paragraphs.length && !loading) {
      readingArea.appendChild(h('div', { className: 'alert alert-info' }, 'Нет абзацев для отображения.'));
    }

    const navFooter = h('div', { className: 'd-flex gap-2 mt-3' },
      h('button', { className: 'btn btn-outline-primary', disabled: atStart || loading, onclick: goPrev }, '◀ 5'),
      h('button', { className: 'btn btn-outline-primary', disabled: atEnd || loading, onclick: goNext }, '5 ▶'),
    );

    mount(container,
      header, controls,
      loading && state.bookMeta ? h('div', { className: 'text-muted mb-2' }, 'Loading paragraphs...') : null,
      readingArea, navFooter, audioEl, playerHost,
      h('div', { 'aria-hidden': 'true', style: { height: state.llmVisible || state.playerVisible ? '140px' : '100vh' } }),
    );
    renderPlayer();
  }

  renderPage();
  if (mainEl) { mainPrevMaxWidth = mainEl.style.maxWidth; mainEl.style.maxWidth = `${state.contentWidth}px`; }

  try {
    const res = await apiFetch(`/book?book_id=${idBook}`);
    if (!res.ok) throw new Error('Failed to load book info');
    state.bookMeta = await res.json();
    state.startParagraph = Number(state.bookMeta?.current_paragraph) || Number(state.bookMeta?.Min_Paragraph_Number);
  } catch (e) {
    console.error(e); state.error = e.message;
  } finally {
    state.loading = false;
  }
  renderPage();
  await loadWindow();

  const onKey = (event) => {
    if (event.key === 'Escape' && state.popup) closePopup();
    else if (event.key === 'Escape' && state.llmVisible) closeLlm();
  };
  window.addEventListener('keydown', onKey);

  return () => {
    window.removeEventListener('keydown', onKey);
    stopLlmTimer();
    if (sparkleCleanup) sparkleCleanup();
    cleanupAudioUrl();
    llmHost.remove();
    popupHost.remove();
    if (mainEl) mainEl.style.maxWidth = mainPrevMaxWidth || '';
    const rootStyle = document.documentElement.style;
    ['--sparkle-a1', '--sparkle-a2', '--sparkle-duration', '--hover-a1', '--hover-a2', '--hover-duration'].forEach((p) => rootStyle.removeProperty(p));
  };
}
