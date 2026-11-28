import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../App';
import SentenceStructure from './SentenceStructure';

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
  const [structureModel, setStructureModel] = useState('');
  const [structureDisplay, setStructureDisplay] = useState('emoji');
  const [structureChunks, setStructureChunks] = useState(false);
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
      setStructureDisplay(data.display || data.default_display || 'emoji');
      setStructureChunks(!!data.chunks);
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
          display: structureDisplay,
          chunks: structureChunks,
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setStructureSettings(data);
      setStructureModel(data.model || structureModel);
      setStructureDisplay(data.display || structureDisplay);
      setStructureChunks(!!data.chunks);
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

      {error && <div className="error">{error}</div>}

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
              присылать абзацы текста с подсветкой слов и озвучкой.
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
            <p className="settings-row">
              <span className="settings-label">Способ отображения</span>
              <select
                value={structureDisplay}
                onChange={(e) => {
                  setStructureDisplay(e.target.value);
                  setStructureSaved(false);
                }}
              >
                {structureSettings.displays.map((mode) => (
                  <option key={mode.id} value={mode.id}>
                    {mode.label}
                    {mode.web || mode.id === 'off'
                      ? ''
                      : mode.telegram
                        ? ' (только Telegram)'
                        : ' (только сайт)'}
                  </option>
                ))}
              </select>
            </p>
            <label className="settings-checkbox">
              <input
                type="checkbox"
                checked={structureChunks}
                onChange={(e) => {
                  setStructureChunks(e.target.checked);
                  setStructureSaved(false);
                }}
              />
              Смысловые группы (работает параллельно с любым способом)
            </label>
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

            {previewStructure && (
              <div className="structure-preview">
                <p className="settings-hint">Пример:</p>
                <SentenceStructure
                  structure={previewStructure}
                  display={structureDisplay}
                  chunks={structureChunks}
                />
              </div>
            )}
          </>
        ) : (
          <p>Загрузка…</p>
        )}
      </section>
    </div>
  );
}

export default AccountSettings;
