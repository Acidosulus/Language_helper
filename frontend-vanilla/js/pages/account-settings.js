import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { getUser } from '../core/auth.js';
import { createUsageStats } from '../components/usage-stats.js';
import { createStorageStats } from '../components/storage-stats.js';
import { createClickLog, createSearchLog } from '../components/activity-log.js';
import { renderSettingsTab } from './account-settings-view.js';

const POLL_INTERVAL_MS = 3000;
const STRUCTURE_PREVIEW_TEXT = 'The old man looked at the sea because it was calm.';

export function renderAccountSettingsPage(root) {
  const user = getUser();
  const state = {
    link: null, loading: true, error: '', code: null, codeLoading: false, unlinking: false, copied: false,
    structureSettings: null, tab: 'settings', structureModel: '', translationModel: 'deepseek',
    telegramDisplay: 'emoji', telegramAnalysis: 'off', telegramChunks: false,
    webDisplay: 'off', webAnalysis: 'off', webChunks: false, dictionary: '', webClickSelect: false,
    webReadingSparkles: false, webReadingHover: false, webClickUnderline: false, webClickTts: false,
    webPopupWordTts: false, webStudyWordsAfterParagraph: false, webRussianDialogues: false,
    morphologyInputMode: 'boundary',
    logTileClicks: false, logSearchQueries: false,
    sparkleCount: 2, sparkleInterval: 5, sparkleDuration: 1.6, sparkleBrightness: 100,
    hoverDuration: 0.45, hoverBrightness: 100,
    structureSaving: false, structureError: '', structureSaved: false, previewStructure: null,
  };
  const host = h('div', { className: 'container mt-4 settings-page' });
  root.appendChild(host);
  let pollTimer = null;
  let previewSeq = 0;

  function stopPoll() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } }

  function applySettingsData(data) {
    state.structureSettings = data;
    state.structureModel = data.model || data.default_model || '';
    state.translationModel = data.translation_model || 'deepseek';
    state.telegramDisplay = data.display || data.default_display || 'emoji';
    state.telegramAnalysis = data.analysis || 'off';
    state.telegramChunks = !!data.chunks;
    state.webDisplay = data.web_display || 'off';
    state.webAnalysis = data.web_analysis || 'off';
    state.webChunks = !!data.web_chunks;
    state.dictionary = data.dictionary || '';
    state.webClickSelect = !!data.web_click_select;
    state.webReadingSparkles = !!data.web_reading_sparkles;
    state.webReadingHover = !!data.web_reading_hover;
    state.webClickUnderline = !!data.web_click_underline;
    state.webClickTts = !!data.web_click_tts;
    state.webPopupWordTts = !!data.web_popup_word_tts;
    state.webStudyWordsAfterParagraph = !!data.web_study_words_after_paragraph;
    state.webRussianDialogues = !!data.web_russian_dialogues;
    state.morphologyInputMode = data.web_morphology_input_mode || 'boundary';
    state.logTileClicks = !!data.log_tile_clicks;
    state.logSearchQueries = !!data.log_search_queries;
    state.sparkleCount = data.web_sparkle_count ?? 2;
    state.sparkleInterval = data.web_sparkle_interval ?? 5;
    state.sparkleDuration = data.web_sparkle_duration ?? 1.6;
    state.sparkleBrightness = data.web_sparkle_brightness ?? 100;
    state.hoverDuration = data.web_hover_duration ?? 0.45;
    state.hoverBrightness = data.web_hover_brightness ?? 100;
  }

  async function fetchStatus() {
    try {
      const res = await apiFetch('/telegram/link');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.link = await res.json();
    } catch (e) {
      console.error('Failed to load telegram link status', e);
      state.error = 'Не удалось получить статус привязки Telegram.';
    } finally {
      state.loading = false;
      render();
    }
    return state.link;
  }

  async function loadStructureSettings() {
    try {
      const res = await apiFetch('/settings/structure');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      applySettingsData(await res.json());
    } catch (e) {
      console.error('Failed to load structure settings', e);
      state.structureError = 'Не удалось загрузить настройки разбора.';
    }
    render();
    loadPreview();
  }

  async function loadPreview() {
    if (!state.structureModel) return;
    const seq = ++previewSeq;
    try {
      const res = await apiFetch('/structure/preview', {
        method: 'POST',
        body: { text: STRUCTURE_PREVIEW_TEXT, model: state.structureModel },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (seq === previewSeq) { state.previewStructure = data; render(); }
    } catch (e) {
      console.error('Structure preview failed', e);
    }
  }

  function schedulePoll() {
    stopPoll();
    if (!state.code || state.link?.linked) return;
    pollTimer = setInterval(async () => {
      const data = await fetchStatus();
      if (data?.linked) { state.code = null; stopPoll(); render(); }
    }, POLL_INTERVAL_MS);
  }

  async function saveStructureSettings() {
    state.structureError = ''; state.structureSaved = false; state.structureSaving = true; render();
    try {
      const res = await apiFetch('/settings/structure', {
        method: 'PUT',
        body: {
          model: state.structureModel,
          translation_model: state.translationModel,
          display: state.telegramDisplay,
          analysis: state.telegramAnalysis,
          chunks: state.telegramChunks,
          web_display: state.webDisplay,
          web_analysis: state.webAnalysis,
          web_chunks: state.webChunks,
          dictionary: state.dictionary,
          web_click_select: state.webClickSelect,
          web_reading_sparkles: state.webReadingSparkles,
          web_reading_hover: state.webReadingHover,
          web_click_underline: state.webClickUnderline,
          web_click_tts: state.webClickTts,
          web_popup_word_tts: state.webPopupWordTts,
          web_study_words_after_paragraph: state.webStudyWordsAfterParagraph,
          web_russian_dialogues: state.webRussianDialogues,
          web_morphology_input_mode: state.morphologyInputMode,
          log_tile_clicks: state.logTileClicks,
          log_search_queries: state.logSearchQueries,
          web_sparkle_count: Number(state.sparkleCount),
          web_sparkle_interval: Number(state.sparkleInterval),
          web_sparkle_duration: Number(state.sparkleDuration),
          web_sparkle_brightness: Number(state.sparkleBrightness),
          web_hover_duration: Number(state.hoverDuration),
          web_hover_brightness: Number(state.hoverBrightness),
        },
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      applySettingsData(await res.json());
      state.structureSaved = true;
      setTimeout(() => { state.structureSaved = false; render(); }, 2000);
    } catch (e) {
      console.error('Failed to save structure settings', e);
      state.structureError = e.message || 'Не удалось сохранить настройки.';
    } finally {
      state.structureSaving = false; render();
    }
  }

  async function requestCode() {
    state.error = ''; state.copied = false; state.codeLoading = true; render();
    try {
      const res = await apiFetch('/telegram/link-code', { method: 'POST' });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      state.code = await res.json();
      schedulePoll();
    } catch (e) {
      console.error('Failed to create link code', e);
      state.error = e.message || 'Не удалось получить код привязки.';
    } finally {
      state.codeLoading = false; render();
    }
  }

  async function unlink() {
    state.error = ''; state.unlinking = true; render();
    try {
      const res = await apiFetch('/telegram/link', { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.code = null; stopPoll();
      await fetchStatus();
    } catch (e) {
      console.error('Failed to unlink telegram', e);
      state.error = 'Не удалось отвязать Telegram.';
    } finally {
      state.unlinking = false; render();
    }
  }

  async function copyCode() {
    if (!state.code) return;
    try {
      await navigator.clipboard.writeText(`/link ${state.code.code}`);
      state.copied = true; render();
      setTimeout(() => { state.copied = false; render(); }, 2000);
    } catch (e) {
      console.error('Clipboard is not available', e);
    }
  }

  function render() {
    const actions = { rerender: render, saveStructureSettings, requestCode, unlink, copyCode };
    const tabBtn = (tabId, label) => h('button', {
      type: 'button',
      className: `nav-button ${state.tab === tabId ? '' : 'secondary'}`,
      onclick: () => { state.tab = tabId; render(); },
    }, label);

    const contentHost = h('div');
    if (state.tab === 'settings') renderSettingsTab(contentHost, state, actions, user);
    else if (state.tab === 'clicks') contentHost.appendChild(createClickLog());
    else if (state.tab === 'searchlog') contentHost.appendChild(createSearchLog());
    else if (state.tab === 'usage') contentHost.appendChild(createUsageStats());
    else contentHost.appendChild(createStorageStats());

    mount(host,
      h('h2', null, 'Настройки аккаунта'),
      h('div', { className: 'settings-tabs' },
        tabBtn('settings', 'Настройки'), tabBtn('clicks', 'Лог переходов'),
        tabBtn('searchlog', 'Лог запросов'), tabBtn('usage', 'Статистика'), tabBtn('storage', 'Хранилище'),
      ),
      state.error ? h('div', { className: 'error' }, state.error) : null,
      contentHost,
    );
  }

  render();
  fetchStatus();
  loadStructureSettings();

  return () => {
    stopPoll();
    previewSeq += 1;
  };
}
