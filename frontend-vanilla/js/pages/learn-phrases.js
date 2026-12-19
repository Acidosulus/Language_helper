import { h, mount } from '../core/dom.js';
import { apiFetch, apiJson } from '../core/api.js';
import { getUser } from '../core/auth.js';
import { navigate } from '../core/router.js';

export async function renderLearnPhrasesPage(root) {
  const user = getUser();
  if (!user) {
    root.appendChild(h('div', null, 'Пожалуйста, войдите в систему, чтобы учить фразы.'));
    return;
  }

  const state = {
    currentPhrase: null,
    loading: true,
    error: '',
    repeatedToday: null,
    playerVisible: false,
    isPlaying: false,
    isPaused: false,
    ttsLoading: false,
    audioUrl: null,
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
    try {
      audioEl.pause();
      audioEl.currentTime = 0;
    } catch (_) { /* ignore */ }
    state.isPlaying = false;
    state.isPaused = false;
    state.playerVisible = false;
    cleanupAudioUrl();
    renderPlayer();
  }

  function pauseAudio() {
    try {
      audioEl.pause();
      state.isPaused = true;
      state.isPlaying = false;
    } catch (_) { /* ignore */ }
    renderPlayer();
  }

  async function resumeAudio() {
    try {
      await audioEl.play();
      state.isPaused = false;
      state.isPlaying = true;
    } catch (_) { /* ignore */ }
    renderPlayer();
  }

  async function playTTS(text) {
    if (!text) return;
    state.ttsLoading = true;
    state.playerVisible = true;
    state.isPlaying = false;
    state.isPaused = false;
    renderAll();
    try {
      const res = await apiFetch('/text_to_speech', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', accept: 'audio/mpeg' },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error('TTS failed');
      const blob = await res.blob();
      const playable = blob.type ? blob : new Blob([blob], { type: 'audio/mpeg' });
      const url = URL.createObjectURL(playable);
      cleanupAudioUrl();
      state.audioUrl = url;
      audioEl.src = url;
      audioEl.onended = () => {
        state.isPlaying = false;
        state.isPaused = false;
        state.playerVisible = false;
        cleanupAudioUrl();
        renderPlayer();
      };
      await audioEl.play();
      state.isPlaying = true;
      state.isPaused = false;
    } catch (e) {
      console.error(e);
      state.playerVisible = false;
      alert('Не удалось озвучить текст');
    } finally {
      state.ttsLoading = false;
      renderAll();
    }
  }

  async function fetchRepeatedToday() {
    try {
      const res = await apiFetch('/phrase/repeated_today');
      if (!res.ok) return;
      state.repeatedToday = await res.json();
      render();
    } catch (_) { /* ignore */ }
  }

  async function fetchNextPhrase(currentId = 0) {
    try {
      state.loading = true;
      render();
      const resp = await apiFetch(`/phrase/next?current_phrase_id=${currentId}`);
      if (!resp.ok) throw new Error('Failed to fetch next phrase');
      state.currentPhrase = await resp.json();
      state.error = '';
      fetchRepeatedToday();
    } catch (err) {
      state.error = err.message;
      if (err.message.includes('401')) navigate('/login');
    } finally {
      state.loading = false;
      render();
    }
  }

  function renderPlayer() {
    if (!state.playerVisible) {
      mount(playerHost);
      return;
    }
    mount(playerHost,
      h('div', {
        className: 'shadow bg-light border-top',
        style: { position: 'fixed', left: 0, right: 0, bottom: 0, zIndex: 1050 },
      },
        h('div', { className: 'container py-2 d-flex align-items-center justify-content-between' },
          h('div', { className: 'd-flex align-items-center gap-2' },
            h('strong', { className: 'me-2', style: { color: '#adb5bd' } }, 'Воспроизведение'),
            state.ttsLoading ? h('span', { className: 'text-muted', style: { color: '#ced4da' } }, 'Загрузка аудио…') : null,
          ),
          h('div', { className: 'btn-group' },
            h('button', { className: 'btn btn-outline-danger btn-sm', title: 'Стоп', 'aria-label': 'Стоп', onclick: stopAudio }, '⏹️'),
            h('button', { className: 'btn btn-outline-secondary btn-sm', title: 'Пауза', 'aria-label': 'Пауза', disabled: !state.isPlaying, onclick: pauseAudio }, '⏸️'),
            h('button', { className: 'btn btn-outline-primary btn-sm', title: 'Продолжить', 'aria-label': 'Продолжить', disabled: !state.isPaused, onclick: resumeAudio }, '▶️'),
          ),
        ),
      ),
    );
  }

  function render() {
    if (state.loading && !state.currentPhrase) {
      mount(host, h('div', null, 'Загрузка фразы...'));
      return;
    }
    const counter = h('div', { className: 'text-center mb-3' },
      h('span', { className: 'text-warning opacity-75' },
        state.repeatedToday?.count != null ? state.repeatedToday.count : '-',
      ),
    );

    const card = state.currentPhrase ? h('div', { className: 'phrase-card' },
      h('div', { className: 'phrase-text' },
        h('h3', null,
          state.currentPhrase.phrase,
          h('button', {
            type: 'button',
            className: 'btn btn-link btn-sm p-0 ms-2 align-baseline',
            title: 'Озвучить фразу',
            disabled: state.ttsLoading,
            style: { verticalAlign: 'baseline', textDecoration: 'none' },
            onclick: () => playTTS(state.currentPhrase.phrase),
          }, state.ttsLoading ? '…' : '🔊'),
        ),
        h('div', { className: 'translation' }, state.currentPhrase.translation),
      ),
      h('button', {
        className: 'next-button',
        disabled: state.loading,
        onclick: () => { if (state.currentPhrase) fetchNextPhrase(state.currentPhrase.id_phrase); },
      }, state.loading ? 'Загрузка...' : 'Следующая фраза'),
    ) : null;

    mount(host, counter, state.error ? h('div', { className: 'error' }, state.error) : null, card, audioEl, playerHost);
    renderPlayer();
  }

  function renderAll() {
    // Re-render phrase view and player together.
    const hadPlayer = state.playerVisible;
    render();
    if (hadPlayer) renderPlayer();
  }

  render();
  await Promise.all([fetchNextPhrase(0), fetchRepeatedToday()]);
}
