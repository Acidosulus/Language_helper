import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../App';
import SentenceStructure from './SentenceStructure';
import UsageStats from './UsageStats';
import StorageStats from './StorageStats';

// Короткие подписи для браузерного селектора отображения.
const WEB_INLINE_LABELS = {
  colors: 'Цвета',
  emoji: 'Метки',
  marks: 'Акценты',
};

function StructurePreview({ structure, display, analysis, chunks, label }) {
  if (!structure) return null;
  return (
    <div className="structure-preview">
      <p className="settings-hint">{label}</p>
      {display !== 'off' || chunks ? (
        <SentenceStructure
          structure={structure}
          display={display}
          chunks={chunks}
          view="text"
        />
      ) : (
        <p className="structure-sentence">{structure.sentence}</p>
      )}
      {analysis !== 'off' && (
        <SentenceStructure
          structure={structure}
          display={analysis}
          view="analysis"
        />
      )}
    </div>
  );
}

const POLL_INTERVAL_MS = 3000;
const STRUCTURE_PREVIEW_TEXT =
  'The old man looked at the sea because it was calm.';

function AccountSettings() {
  const apiUrl = process.env.REACT_APP_API_URL;
  const { user } = useAuth();

  const [link, setLink] = useState(null); // {linked, telegram_username, ...}
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [code, setCode] = useState(null); // {code, deep_link, expires_at}
  const [codeLoading, setCodeLoading] = useState(false);
  const [unlinking, setUnlinking] = useState(false);
  const [copied, setCopied] = useState(false);
  const pollRef = useRef(null);

  const [structureSettings, setStructureSettings] = useState(null);
  const [tab, setTab] = useState('settings');
  const [structureModel, setStructureModel] = useState('');
  const [translationModel, setTranslationModel] = useState('deepseek');
  const [telegramDisplay, setTelegramDisplay] = useState('emoji');
  const [telegramAnalysis, setTelegramAnalysis] = useState('off');
  const [telegramChunks, setTelegramChunks] = useState(false);
  const [webDisplay, setWebDisplay] = useState('off');
  const [webAnalysis, setWebAnalysis] = useState('off');
  const [webChunks, setWebChunks] = useState(false);
  const [webClickSelect, setWebClickSelect] = useState(false);
  const [webReadingSparkles, setWebReadingSparkles] = useState(false);
  const [webReadingHover, setWebReadingHover] = useState(false);
  const [webClickUnderline, setWebClickUnderline] = useState(false);
  const [webClickTts, setWebClickTts] = useState(false);
  const [webPopupWordTts, setWebPopupWordTts] = useState(false);
  const [webStudyWordsAfterParagraph, setWebStudyWordsAfterParagraph] =
    useState(false);
  const [webRussianDialogues, setWebRussianDialogues] = useState(false);
  const [morphologyInputMode, setMorphologyInputMode] = useState('boundary');
  const [sparkleCount, setSparkleCount] = useState(2);
  const [sparkleInterval, setSparkleInterval] = useState(5);
  const [sparkleDuration, setSparkleDuration] = useState(1.6);
  const [sparkleBrightness, setSparkleBrightness] = useState(100);
  const [hoverDuration, setHoverDuration] = useState(0.45);
  const [hoverBrightness, setHoverBrightness] = useState(100);
  const [structureSaving, setStructureSaving] = useState(false);
  const [structureError, setStructureError] = useState('');
  const [structureSaved, setStructureSaved] = useState(false);
  const [previewStructure, setPreviewStructure] = useState(null);

  const fetchStatus = useCallback(async () => {
    try {
      const res = await fetch(`${apiUrl}/telegram/link`, {
        credentials: 'include',
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setLink(data);
      return data;
    } catch (e) {
      console.error('Failed to load telegram link status', e);
      setError('Не удалось получить статус привязки Telegram.');
      return null;
    } finally {
      setLoading(false);
    }
  }, [apiUrl]);

  useEffect(() => {
    fetchStatus();
  }, [fetchStatus]);

  const loadStructureSettings = useCallback(async () => {
    try {
      const res = await fetch(`${apiUrl}/settings/structure`, {
        credentials: 'include',
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setStructureSettings(data);
      setStructureModel(data.model || data.default_model || '');
      setTranslationModel(data.translation_model || 'deepseek');
      setTelegramDisplay(data.display || data.default_display || 'emoji');
      setTelegramAnalysis(data.analysis || 'off');
      setTelegramChunks(!!data.chunks);
      setWebDisplay(data.web_display || 'off');
      setWebAnalysis(data.web_analysis || 'off');
      setWebChunks(!!data.web_chunks);
      setWebClickSelect(!!data.web_click_select);
      setWebReadingSparkles(!!data.web_reading_sparkles);
      setWebReadingHover(!!data.web_reading_hover);
      setWebClickUnderline(!!data.web_click_underline);
      setWebClickTts(!!data.web_click_tts);
      setWebPopupWordTts(!!data.web_popup_word_tts);
      setWebStudyWordsAfterParagraph(
        !!data.web_study_words_after_paragraph
      );
      setWebRussianDialogues(!!data.web_russian_dialogues);
      setMorphologyInputMode(data.web_morphology_input_mode || 'boundary');
      setSparkleCount(data.web_sparkle_count ?? 2);
      setSparkleInterval(data.web_sparkle_interval ?? 5);
      setSparkleDuration(data.web_sparkle_duration ?? 1.6);
      setSparkleBrightness(data.web_sparkle_brightness ?? 100);
      setHoverDuration(data.web_hover_duration ?? 0.45);
      setHoverBrightness(data.web_hover_brightness ?? 100);
    } catch (e) {
      console.error('Failed to load structure settings', e);
      setStructureError('Не удалось загрузить настройки разбора.');
    }
  }, [apiUrl]);

  useEffect(() => {
    loadStructureSettings();
  }, [loadStructureSettings]);

  useEffect(() => {
    if (!structureModel) return undefined;
    const controller = new AbortController();
    fetch(`${apiUrl}/structure/preview`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: STRUCTURE_PREVIEW_TEXT,
        model: structureModel,
      }),
      signal: controller.signal,
    })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(setPreviewStructure)
      .catch((e) => {
        if (e.name !== 'AbortError') {
          console.error('Structure preview failed', e);
        }
      });
    return () => controller.abort();
  }, [apiUrl, structureModel]);

  const saveStructureSettings = async () => {
    setStructureError('');
    setStructureSaved(false);
    setStructureSaving(true);
    try {
      const res = await fetch(`${apiUrl}/settings/structure`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: structureModel,
          translation_model: translationModel,
          display: telegramDisplay,
          analysis: telegramAnalysis,
          chunks: telegramChunks,
          web_display: webDisplay,
          web_analysis: webAnalysis,
          web_chunks: webChunks,
          web_click_select: webClickSelect,
          web_reading_sparkles: webReadingSparkles,
          web_reading_hover: webReadingHover,
          web_click_underline: webClickUnderline,
          web_click_tts: webClickTts,
          web_popup_word_tts: webPopupWordTts,
          web_study_words_after_paragraph: webStudyWordsAfterParagraph,
          web_russian_dialogues: webRussianDialogues,
          web_morphology_input_mode: morphologyInputMode,
          web_sparkle_count: Number(sparkleCount),
          web_sparkle_interval: Number(sparkleInterval),
          web_sparkle_duration: Number(sparkleDuration),
          web_sparkle_brightness: Number(sparkleBrightness),
          web_hover_duration: Number(hoverDuration),
          web_hover_brightness: Number(hoverBrightness),
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setStructureSettings(data);
      setStructureModel(data.model || structureModel);
      setTranslationModel(data.translation_model || translationModel);
      setTelegramDisplay(data.display || telegramDisplay);
      setTelegramAnalysis(data.analysis || telegramAnalysis);
      setTelegramChunks(!!data.chunks);
      setWebDisplay(data.web_display || webDisplay);
      setWebAnalysis(data.web_analysis || webAnalysis);
      setWebChunks(!!data.web_chunks);
      setWebClickSelect(!!data.web_click_select);
      setWebReadingSparkles(!!data.web_reading_sparkles);
      setWebReadingHover(!!data.web_reading_hover);
      setWebClickUnderline(!!data.web_click_underline);
      setWebClickTts(!!data.web_click_tts);
      setWebPopupWordTts(!!data.web_popup_word_tts);
      setWebStudyWordsAfterParagraph(
        !!data.web_study_words_after_paragraph
      );
      setWebRussianDialogues(!!data.web_russian_dialogues);
      setMorphologyInputMode(data.web_morphology_input_mode || 'boundary');
      setSparkleCount(data.web_sparkle_count ?? 2);
      setSparkleInterval(data.web_sparkle_interval ?? 5);
      setSparkleDuration(data.web_sparkle_duration ?? 1.6);
      setSparkleBrightness(data.web_sparkle_brightness ?? 100);
      setHoverDuration(data.web_hover_duration ?? 0.45);
      setHoverBrightness(data.web_hover_brightness ?? 100);
      setStructureSaved(true);
      setTimeout(() => setStructureSaved(false), 2000);
    } catch (e) {
      console.error('Failed to save structure settings', e);
      setStructureError(e.message || 'Не удалось сохранить настройки.');
    } finally {
      setStructureSaving(false);
    }
  };

  // Пока показан код, опрашиваем статус: пользователь подтверждает его в боте.
  useEffect(() => {
    if (!code || link?.linked) return undefined;
    pollRef.current = setInterval(async () => {
      const data = await fetchStatus();
      if (data?.linked) {
        setCode(null);
      }
    }, POLL_INTERVAL_MS);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [code, link?.linked, fetchStatus]);

  const requestCode = async () => {
    setError('');
    setCopied(false);
    setCodeLoading(true);
    try {
      const res = await fetch(`${apiUrl}/telegram/link-code`, {
        method: 'POST',
        credentials: 'include',
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      setCode(await res.json());
    } catch (e) {
      console.error('Failed to create link code', e);
      setError(e.message || 'Не удалось получить код привязки.');
    } finally {
      setCodeLoading(false);
    }
  };

  const unlink = async () => {
    setError('');
    setUnlinking(true);
    try {
      const res = await fetch(`${apiUrl}/telegram/link`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setCode(null);
      await fetchStatus();
    } catch (e) {
      console.error('Failed to unlink telegram', e);
      setError('Не удалось отвязать Telegram.');
    } finally {
      setUnlinking(false);
    }
  };

  const copyCode = async () => {
    if (!code) return;
    // Копируем готовую команду: её можно вставить в чат одним сообщением.
    try {
      await navigator.clipboard.writeText(`/link ${code.code}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (e) {
      console.error('Clipboard is not available', e);
    }
  };

  const expiresAt = code ? new Date(code.expires_at) : null;

  return (
    <div className="container mt-4 settings-page">
      <h2>Настройки аккаунта</h2>

      <div className="settings-tabs">
        <button
          type="button"
          className={`nav-button ${tab === 'settings' ? '' : 'secondary'}`}
          onClick={() => setTab('settings')}
        >
          Настройки
        </button>
        <button
          type="button"
          className={`nav-button ${tab === 'usage' ? '' : 'secondary'}`}
          onClick={() => setTab('usage')}
        >
          Статистика
        </button>
        <button
          type="button"
          className={`nav-button ${tab === 'storage' ? '' : 'secondary'}`}
          onClick={() => setTab('storage')}
        >
          Хранилище
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      {tab === 'settings' && (
        <>
      <section className="settings-section">
        <h3>Аккаунт</h3>
        <p className="settings-row">
          <span className="settings-label">Логин</span>
          <span>{user?.username}</span>
        </p>
      </section>

      <section className="settings-section">
        <h3>Telegram</h3>

        {loading ? (
          <p>Загрузка…</p>
        ) : link?.linked ? (
          <>
            <p className="settings-row">
              <span className="settings-label">Статус</span>
              <span className="settings-ok">Привязан</span>
            </p>
            <p className="settings-row">
              <span className="settings-label">Аккаунт</span>
              <span>
                {link.telegram_username
                  ? `@${link.telegram_username}`
                  : link.telegram_first_name || 'Telegram'}
              </span>
            </p>
            {link.linked_at && (
              <p className="settings-row">
                <span className="settings-label">Привязан</span>
                <span>{new Date(link.linked_at).toLocaleString()}</span>
              </p>
            )}
            <button
              type="button"
              className="nav-button secondary"
              onClick={unlink}
              disabled={unlinking}
            >
              {unlinking ? 'Отвязываем…' : 'Отвязать Telegram'}
            </button>
          </>
        ) : (
          <>
            <p className="settings-hint">
              Привяжите Telegram, чтобы читать книги в боте: он будет
              присылать абзацы текста с подсветкой слов и озвучкой. Книгу
              также можно отправить боту файлом .txt, .fb2 или .epub.
            </p>

            {!code ? (
              <button
                type="button"
                className="nav-button"
                onClick={requestCode}
                disabled={codeLoading}
              >
                {codeLoading ? 'Получаем код…' : 'Привязать Telegram'}
              </button>
            ) : (
              <div className="settings-code">
                <p>Отправьте боту эту команду:</p>
                <p>
                  <code className="settings-code-value">/link {code.code}</code>
                </p>
                <p className="settings-hint">
                  Можно отправить и просто код — бот поймёт без команды.
                  Код действует до{' '}
                  {expiresAt ? expiresAt.toLocaleTimeString() : '—'}.
                </p>
                <div className="settings-actions">
                  <button
                    type="button"
                    className="nav-button"
                    onClick={copyCode}
                  >
                    {copied ? 'Скопировано' : 'Скопировать команду'}
                  </button>
                  {code.deep_link && (
                    <a
                      className="nav-button secondary"
                      href={code.deep_link}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Открыть бота
                    </a>
                  )}
                  <button
                    type="button"
                    className="nav-button secondary"
                    onClick={requestCode}
                    disabled={codeLoading}
                  >
                    Новый код
                  </button>
                </div>
                <p className="settings-hint">
                  Страница обновится автоматически, когда бот подтвердит
                  привязку.
                </p>
              </div>
            )}
          </>
        )}
      </section>

      <section className="settings-section">
        <h3>Разбор предложений</h3>
        <p className="settings-hint">
          Бот и сайт могут подсказывать структуру английского предложения:
          где подлежащее, сказуемое, дополнение и придаточное. Разбор
          делается локально (spaCy), без внешних сервисов.
        </p>

        {structureError && <div className="error">{structureError}</div>}

        {structureSettings ? (
          <>
            <div className="settings-group">
            <h4 className="settings-subtitle">Telegram (бот)</h4>
            <p className="settings-row">
              <span className="settings-label">Способ отображения</span>
              <select
                value={telegramDisplay}
                onChange={(e) => {
                  setTelegramDisplay(e.target.value);
                  setStructureSaved(false);
                }}
              >
                {structureSettings.displays
                  .filter((mode) => mode.web_inline)
                  .map((mode) => (
                    <option key={mode.id} value={mode.id}>
                      {mode.label}
                    </option>
                  ))}
              </select>
            </p>
            <label className="settings-checkbox">
              <input
                type="checkbox"
                checked={telegramChunks}
                onChange={(e) => {
                  setTelegramChunks(e.target.checked);
                  setStructureSaved(false);
                }}
              />
              Смысловые группы (работает параллельно с любым способом)
            </label>
            <p className="settings-row">
              <span className="settings-label">Дополнительное пояснение</span>
              <select
                value={telegramAnalysis}
                onChange={(e) => {
                  setTelegramAnalysis(e.target.value);
                  setStructureSaved(false);
                }}
              >
                {structureSettings.displays
                  .filter((mode) => mode.web_analysis)
                  .map((mode) => (
                    <option key={mode.id} value={mode.id}>
                      {mode.label}
                    </option>
                  ))}
              </select>
            </p>
              <StructurePreview
                structure={previewStructure}
                display={telegramDisplay}
                analysis={telegramAnalysis}
                chunks={telegramChunks}
                label="Пример (Telegram):"
              />
            </div>

            <div className="settings-group">
            <h4 className="settings-subtitle">Браузер (сайт)</h4>
            <p className="settings-row">
              <span className="settings-label">Способ отображения</span>
              <select
                value={webDisplay}
                onChange={(e) => {
                  setWebDisplay(e.target.value);
                  setStructureSaved(false);
                }}
              >
                {structureSettings.displays
                  .filter((mode) => mode.web_inline)
                  .map((mode) => (
                    <option key={mode.id} value={mode.id}>
                      {WEB_INLINE_LABELS[mode.id] || mode.label}
                    </option>
                  ))}
              </select>
            </p>
            <label className="settings-checkbox">
              <input
                type="checkbox"
                checked={webChunks}
                onChange={(e) => {
                  setWebChunks(e.target.checked);
                  setStructureSaved(false);
                }}
              />
              Смысловые группы (работает параллельно с любым способом)
            </label>
            <p className="settings-row">
              <span className="settings-label">Дополнительное пояснение</span>
              <select
                value={webAnalysis}
                onChange={(e) => {
                  setWebAnalysis(e.target.value);
                  setStructureSaved(false);
                }}
              >
                {structureSettings.displays
                  .filter((mode) => mode.web_analysis)
                  .map((mode) => (
                    <option key={mode.id} value={mode.id}>
                      {mode.label}
                    </option>
                  ))}
              </select>
            </p>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webClickSelect}
                  onChange={(e) => {
                    setWebClickSelect(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Выделять предложение по клику (для копирования)
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webReadingSparkles}
                  onChange={(e) => {
                    setWebReadingSparkles(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Искры на словах (периодическое вспыхивание)
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webReadingHover}
                  onChange={(e) => {
                    setWebReadingHover(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Подсветка слов при наведении курсора
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webClickUnderline}
                  onChange={(e) => {
                    setWebClickUnderline(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Подчёркивать предложение по клику (волнистой чертой)
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webClickTts}
                  onChange={(e) => {
                    setWebClickTts(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Озвучивать предложение по клику (кнопка 🔊 скрывается)
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webPopupWordTts}
                  onChange={(e) => {
                    setWebPopupWordTts(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Озвучивать предложение по клику на слово в карточке перевода (кнопка 🔊 скрывается)
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webStudyWordsAfterParagraph}
                  onChange={(e) => {
                    setWebStudyWordsAfterParagraph(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Показывать слова на изучении после абзаца (перевод и транскрипция)
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={webRussianDialogues}
                  onChange={(e) => {
                    setWebRussianDialogues(e.target.checked);
                    setStructureSaved(false);
                  }}
                />
                Диалоги в стиле русской типографики (тире вместо кавычек)
              </label>
              <div className={`settings-effects${webReadingSparkles ? '' : ' settings-effects-muted'}`}>
                <p className="settings-row">
                  <span className="settings-label">Слов за вспышку</span>
                  <input
                    type="range"
                    min="1"
                    max="8"
                    step="1"
                    value={sparkleCount}
                    onChange={(e) => {
                      setSparkleCount(Number(e.target.value));
                      setStructureSaved(false);
                    }}
                  />
                  <span className="settings-value">{sparkleCount}</span>
                </p>
                <p className="settings-row">
                  <span className="settings-label">Пауза между вспышками</span>
                  <input
                    type="range"
                    min="1"
                    max="20"
                    step="1"
                    value={sparkleInterval}
                    onChange={(e) => {
                      setSparkleInterval(Number(e.target.value));
                      setStructureSaved(false);
                    }}
                  />
                  <span className="settings-value">{sparkleInterval} с</span>
                </p>
                <p className="settings-row">
                  <span className="settings-label">Длительность вспышки</span>
                  <input
                    type="range"
                    min="0.4"
                    max="4"
                    step="0.2"
                    value={sparkleDuration}
                    onChange={(e) => {
                      setSparkleDuration(Number(e.target.value));
                      setStructureSaved(false);
                    }}
                  />
                  <span className="settings-value">{Number(sparkleDuration).toFixed(1)} с</span>
                </p>
                <p className="settings-row">
                  <span className="settings-label">Яркость вспышек</span>
                  <input
                    type="range"
                    min="10"
                    max="100"
                    step="10"
                    value={sparkleBrightness}
                    onChange={(e) => {
                      setSparkleBrightness(Number(e.target.value));
                      setStructureSaved(false);
                    }}
                  />
                  <span className="settings-value">{sparkleBrightness}%</span>
                </p>
              </div>
              <div className={`settings-effects${webReadingHover ? '' : ' settings-effects-muted'}`}>
                <p className="settings-row">
                  <span className="settings-label">Плавность подсветки</span>
                  <input
                    type="range"
                    min="0.1"
                    max="2"
                    step="0.05"
                    value={hoverDuration}
                    onChange={(e) => {
                      setHoverDuration(Number(e.target.value));
                      setStructureSaved(false);
                    }}
                  />
                  <span className="settings-value">{Number(hoverDuration).toFixed(2)} с</span>
                </p>
                <p className="settings-row">
                  <span className="settings-label">Яркость подсветки</span>
                  <input
                    type="range"
                    min="10"
                    max="100"
                    step="10"
                    value={hoverBrightness}
                    onChange={(e) => {
                      setHoverBrightness(Number(e.target.value));
                      setStructureSaved(false);
                    }}
                  />
                  <span className="settings-value">{hoverBrightness}%</span>
                </p>
              </div>
              <StructurePreview
                structure={previewStructure}
                display={webDisplay}
                analysis={webAnalysis}
                chunks={webChunks}
                label="Пример (браузер):"
              />
            </div>

            <div className="settings-group">
            <h4 className="settings-subtitle">
              Модель разбора (общая для бота и сайта)
            </h4>
            <p className="settings-row">
              <span className="settings-label">Модель разбора</span>
              <select
                value={structureModel}
                onChange={(e) => {
                  setStructureModel(e.target.value);
                  setStructureSaved(false);
                }}
              >
                {structureSettings.models.map((model) => (
                  <option key={model} value={model}>
                    {model}
                  </option>
                ))}
              </select>
            </p>
            </div>

            <div className="settings-group">
              <h4 className="settings-subtitle">
                Перевод (общий для бота и сайта)
              </h4>
              <p className="settings-row">
                <span className="settings-label">Модель перевода</span>
                <select
                  value={translationModel}
                  onChange={(e) => {
                    setTranslationModel(e.target.value);
                    setStructureSaved(false);
                  }}
                >
                  <option value="deepseek">DeepSeek Flash (облако)</option>
                  <option value="opus">OPUS-MT (локально)</option>
                </select>
              </p>
              <p className="settings-hint">
                Объяснение предложения всегда использует облачную DeepSeek.
              </p>
            </div>

            <div className="settings-group">
              <h4 className="settings-subtitle">Тренировки (сайт)</h4>
              <p className="settings-row">
                <span className="settings-label">Ввод морфем</span>
                <select
                  value={morphologyInputMode}
                  onChange={(e) => {
                    setMorphologyInputMode(e.target.value);
                    setStructureSaved(false);
                  }}
                >
                  <option value="boundary">
                    Границы между буквами
                  </option>
                  <option value="fields">
                    Поля с частями слова
                  </option>
                </select>
              </p>
              <p className="settings-hint">
                Способ указания морфем в разделе «Тренировки → Морфология».
              </p>
            </div>
            <div className="settings-actions">
              <button
                type="button"
                className="nav-button"
                onClick={saveStructureSettings}
                disabled={structureSaving}
              >
                {structureSaved
                  ? 'Сохранено'
                  : structureSaving
                    ? 'Сохраняем…'
                    : 'Сохранить настройки разбора'}
              </button>
            </div>
          </>
        ) : (
          <p>Загрузка…</p>
        )}
      </section>
        </>
      )}

      {tab === 'usage' && <UsageStats apiUrl={apiUrl} />}
      {tab === 'storage' && <StorageStats apiUrl={apiUrl} />}
    </div>
  );
}

export default AccountSettings;
