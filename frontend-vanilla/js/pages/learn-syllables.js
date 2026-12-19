import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { navigate } from '../core/router.js';

export async function renderLearnSyllablesPage(root) {
  const state = {
    currentSyllable: null, loading: true, error: '', repeatedToday: null,
    playerVisible: false, isPlaying: false, isPaused: false, ttsLoading: false, audioUrl: null,
  };
  const host = h('div', { className: 'learn-container' });
  const audioEl = h('audio', { style: { display: 'none' } });
  const playerHost = h('div');
  root.appendChild(host);

  function cleanupAudioUrl() {
    if (state.audioUrl) URL.revokeObjectURL(state.audioUrl);
    state.audioUrl = null;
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

  async function playTTS(text) {
    if (!text) return;
    state.ttsLoading = true; state.playerVisible = true; state.isPlaying = false; state.isPaused = false;
    render();
    try {
      const res = await apiFetch('/text_to_speech', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', accept: 'audio/mpeg' },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error('TTS failed');
      const blob = await res.blob();
      const playable = blob.type ? blob : new Blob([blob], { type: 'audio/mpeg' });
      cleanupAudioUrl();
      state.audioUrl = URL.createObjectURL(playable);
      audioEl.src = state.audioUrl;
      audioEl.onended = () => {
        state.isPlaying = false; state.isPaused = false; state.playerVisible = false;
        cleanupAudioUrl(); renderPlayer();
      };
      await audioEl.play();
      state.isPlaying = true; state.isPaused = false;
    } catch (e) {
      console.error(e); state.playerVisible = false; alert('Не удалось озвучить текст');
    } finally {
      state.ttsLoading = false; render();
    }
  }

  async function fetchRepeatedToday() {
    try {
      const res = await apiFetch('/syllable/repeated_today');
      if (!res.ok) return;
      state.repeatedToday = await res.json();
      render();
    } catch (_) { /* ignore */ }
  }

  async function fetchNextSyllable(currentId = 0) {
    try {
      state.loading = true; render();
      const resp = await apiFetch(`/syllable/next?current_syllable_id=${currentId}`);
      if (!resp.ok) throw new Error('Ошибка при загрузке слова');
      const data = await resp.json();
      if (!data) { state.currentSyllable = null; state.error = 'Все слова изучены!'; }
      else { state.currentSyllable = data; state.error = ''; fetchRepeatedToday(); }
    } catch (err) {
      state.error = err.message;
      if (err.message.includes('401')) navigate('/login');
    } finally {
      state.loading = false; render();
    }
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

  function speakBtn(text, title) {
    return h('button', {
      type: 'button',
      className: 'btn btn-link btn-sm p-0 ms-2 align-baseline',
      title,
      disabled: state.ttsLoading,
      style: { verticalAlign: 'baseline', textDecoration: 'none' },
      onclick: () => playTTS(text),
    }, state.ttsLoading ? '…' : '🔊');
  }

  function renderCard() {
    if (state.loading && !state.currentSyllable) return h('div', null, 'Загрузка...');
    const s = state.currentSyllable;
    if (!s) return h('div', { className: 'no-syllables' }, h('p', null, 'Нет доступных слов для изучения'));
    return h('div', { className: 'phrase-card' },
      h('div', { className: 'phrase-text' },
        h('h3', { className: 'syllable' }, s.word),
        s.transcription ? h('div', { className: 'transcription' }, `[${s.transcription}]`) : null,
        s.translations ? h('div', { className: 'translation' }, s.translations) : null,
        s.examples ? h('div', { className: 'examples' }, h('strong', null, 'Примеры:'), ` ${s.examples}`, speakBtn(s.examples, 'Озвучить примеры')) : null,
        s.paragraphs && s.paragraphs.length > 0 ? h('div', { className: 'paragraphs' },
          s.paragraphs.map((para) => h('div', { className: 'paragraph' },
            h('div', { className: 'example' }, para.example, speakBtn(para.example, 'Озвучить пример')),
            para.translate ? h('div', { className: 'example-translation' }, para.translate) : null,
          )),
        ) : null,
      ),
      h('button', {
        className: 'next-button',
        disabled: state.loading,
        onclick: () => {
          if (!state.currentSyllable) return;
          try { window.scrollTo({ top: 0, behavior: 'smooth' }); } catch (_) { /* ignore */ }
          fetchNextSyllable(state.currentSyllable.syllable_id);
        },
      }, state.loading ? 'Loading...' : 'Next Word'),
    );
  }

  function render() {
    mount(host,
      h('div', { className: 'text-center mb-3' },
        h('span', { className: 'text-warning opacity-75' }, state.repeatedToday?.count != null ? state.repeatedToday.count : '-')),
      state.error ? h('div', { className: 'error' }, state.error) : null,
      renderCard(),
      audioEl,
      playerHost,
    );
    renderPlayer();
  }

  render();
  await Promise.all([fetchNextSyllable(), fetchRepeatedToday()]);
}
