import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { MORPHEME_TYPES, morphemeLabel } from './morphologyTypes';

const DEFAULT_TYPE = 'root';

function buildSegments(word, boundaries, typeByStart) {
  const segments = [];
  let start = 0;
  for (let i = 1; i < word.length; i += 1) {
    if (boundaries[i - 1]) {
      segments.push({
        text: word.slice(start, i),
        start,
        type: typeByStart[start] || DEFAULT_TYPE,
      });
      start = i;
    }
  }
  segments.push({
    text: word.slice(start),
    start,
    type: typeByStart[start] || DEFAULT_TYPE,
  });
  return segments;
}

function ResultMorphemes({ morphemes }) {
  return (
    <div className="morph-result-word">
      {(morphemes || []).map((item, idx) => (
        <span
          key={`${item.text}-${idx}`}
          className={`morph-chip morph-chip-${item.type}`}
        >
          <span className="morph-chip-text">{item.text}</span>
          <span className="morph-chip-type">{morphemeLabel(item.type)}</span>
        </span>
      ))}
    </div>
  );
}

function MorphologyTraining() {
  const apiUrl = process.env.REACT_APP_API_URL;

  const [mode, setMode] = useState('boundary');
  const [word, setWord] = useState('');
  const [boundaries, setBoundaries] = useState([]);
  const [typeByStart, setTypeByStart] = useState({ 0: DEFAULT_TYPE });
  const [fields, setFields] = useState([{ text: '', type: DEFAULT_TYPE }]);

  const [loadingTask, setLoadingTask] = useState(true);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const seenRef = useRef([]);

  const segments = useMemo(
    () => buildSegments(word, boundaries, typeByStart),
    [word, boundaries, typeByStart]
  );

  const resetAnswer = useCallback((nextWord) => {
    setBoundaries(
      Array(Math.max((nextWord || '').length - 1, 0)).fill(false)
    );
    setTypeByStart({ 0: DEFAULT_TYPE });
    setFields([{ text: '', type: DEFAULT_TYPE }]);
    setResult(null);
    setError('');
  }, []);

  const loadSettings = useCallback(async () => {
    try {
      const res = await fetch(`${apiUrl}/settings/structure`, {
        credentials: 'include',
      });
      if (!res.ok) return;
      const data = await res.json();
      if (data.web_morphology_input_mode) {
        setMode(data.web_morphology_input_mode);
      }
    } catch (e) {
      console.error('Failed to load morphology settings', e);
    }
  }, [apiUrl]);

  const loadTask = useCallback(async () => {
    setLoadingTask(true);
    setError('');
    try {
      const res = await fetch(`${apiUrl}/training/morphology/task`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ exclude_words: seenRef.current }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const nextWord = data.word || '';
      setWord(nextWord);
      resetAnswer(nextWord);
      if (nextWord) {
        const nextSeen = [
          nextWord,
          ...seenRef.current.filter((item) => item !== nextWord),
        ].slice(0, 20);
        seenRef.current = nextSeen;
        try {
          localStorage.setItem(
            'morphologySeenWords',
            JSON.stringify(nextSeen)
          );
        } catch (_) {
          // localStorage может быть недоступен
        }
      }
    } catch (e) {
      console.error('Failed to load morphology task', e);
      setWord('');
      setError(e.message || 'Не удалось получить задание.');
    } finally {
      setLoadingTask(false);
    }
  }, [apiUrl, resetAnswer]);

  useEffect(() => {
    try {
      const saved = JSON.parse(
        localStorage.getItem('morphologySeenWords') || '[]'
      );
      if (Array.isArray(saved)) {
        seenRef.current = saved.filter(
          (item) => typeof item === 'string' && item
        );
      }
    } catch (_) {
      seenRef.current = [];
    }
    loadSettings();
    loadTask();
  }, [loadSettings, loadTask]);

  const toggleBoundary = (index) => {
    setBoundaries((prev) => {
      const next = [...prev];
      next[index] = !next[index];
      return next;
    });
    setResult(null);
  };

  const setSegmentType = (start, type) => {
    setTypeByStart((prev) => ({ ...prev, [start]: type }));
    setResult(null);
  };

  const updateField = (index, patch) => {
    setFields((prev) =>
      prev.map((item, i) => (i === index ? { ...item, ...patch } : item))
    );
    setResult(null);
  };

  const addField = () => {
    setFields((prev) => [...prev, { text: '', type: DEFAULT_TYPE }]);
  };

  const removeField = (index) => {
    setFields((prev) => prev.filter((_, i) => i !== index));
  };

  const collectMorphemes = () => {
    if (mode === 'boundary') {
      return segments.map((seg) => ({ text: seg.text, type: seg.type }));
    }
    return fields
      .map((item) => ({
        text: item.text.trim().toLowerCase(),
        type: item.type,
      }))
      .filter((item) => item.text);
  };

  const submit = async () => {
    if (!word) return;
    const morphemes = collectMorphemes();
    if (!morphemes.length) {
      setError('Укажите хотя бы одну морфему.');
      return;
    }
    const joined = morphemes.map((item) => item.text).join('');
    if (joined.toLowerCase() !== word.toLowerCase()) {
      setError(
        `Части «${joined}» не складываются в слово «${word}».`
      );
      return;
    }
    setChecking(true);
    setError('');
    try {
      const res = await fetch(`${apiUrl}/training/morphology/check`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ word, morphemes }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      setResult(data);
    } catch (e) {
      console.error('Failed to check morphology', e);
      setError(e.message || 'Не удалось проверить ответ.');
    } finally {
      setChecking(false);
    }
  };

  const fieldsJoined = fields.map((item) => item.text).join('');

  return (
    <div className="container training-page">
      <div className="training-header">
        <h2>Морфология</h2>
        <Link to="/training" className="nav-link">
          ← К тренировкам
        </Link>
      </div>

      <div className="settings-section morphology-panel">
        <p className="settings-hint">
          Разбейте слово на морфемы и укажите тип каждой части. Способ ввода
          можно сменить в{' '}
          <Link to="/settings" className="training-link">
            настройках
          </Link>
          . Текущий способ:{' '}
          <strong>
            {mode === 'boundary' ? 'границы между буквами' : 'поля с частями'}
          </strong>
          .
        </p>

        {error && <div className="error">{error}</div>}

        {loadingTask ? (
          <p>Генерация слова…</p>
        ) : word ? (
          <>
            <div className="morph-task-word">
              <span className="settings-label">Слово:</span>
              <strong>{word}</strong>
            </div>

            {mode === 'boundary' ? (
              <>
                <p className="settings-hint">
                  Нажимайте на промежутки между буквами, чтобы поставить
                  границы морфем, затем выберите тип для каждой части.
                </p>
                <div className="morph-word-editor">
                  {word.split('').map((ch, i) => (
                    <React.Fragment key={i}>
                      <span className="morph-char">{ch}</span>
                      {i < word.length - 1 && (
                        <button
                          type="button"
                          className={`morph-gap${
                            boundaries[i] ? ' active' : ''
                          }`}
                          onClick={() => toggleBoundary(i)}
                          title="Поставить или убрать границу морфемы"
                        >
                          {boundaries[i] ? '│' : ''}
                        </button>
                      )}
                    </React.Fragment>
                  ))}
                </div>
                <div className="morph-segments">
                  {segments.map((seg) => (
                    <div className="morph-segment" key={seg.start}>
                      <span className="morph-segment-text">{seg.text}</span>
                      <select
                        value={seg.type}
                        onChange={(e) =>
                          setSegmentType(seg.start, e.target.value)
                        }
                      >
                        {MORPHEME_TYPES.map((type) => (
                          <option key={type.id} value={type.id}>
                            {type.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="morph-fields">
                <p className="settings-hint">
                  Введите части слова по порядку (без пробелов), чтобы они
                  складывались в исходное слово.
                </p>
                {fields.map((item, idx) => (
                  <div className="morph-field-row" key={idx}>
                    <input
                      type="text"
                      value={item.text}
                      placeholder="часть слова"
                      onChange={(e) =>
                        updateField(idx, { text: e.target.value })
                      }
                    />
                    <select
                      value={item.type}
                      onChange={(e) =>
                        updateField(idx, { type: e.target.value })
                      }
                    >
                      {MORPHEME_TYPES.map((type) => (
                        <option key={type.id} value={type.id}>
                          {type.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="tile-action delete"
                      onClick={() => removeField(idx)}
                      disabled={fields.length <= 1}
                      title="Удалить морфему"
                    >
                      ✕
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  className="nav-button secondary"
                  onClick={addField}
                >
                  + Морфема
                </button>
                <p className="morph-preview">
                  Слово из частей:{' '}
                  <strong>{fieldsJoined || '—'}</strong>
                </p>
              </div>
            )}

            <div className="morph-actions">
              <button
                type="button"
                className="nav-button"
                onClick={submit}
                disabled={checking || !!result}
              >
                {checking ? 'Проверка…' : 'Проверить'}
              </button>
              <button
                type="button"
                className="nav-button secondary"
                onClick={loadTask}
                disabled={loadingTask || checking}
              >
                Новое слово
              </button>
            </div>

            {result && (
              <div className="morph-result">
                <h4 className="settings-subtitle">Верный разбор</h4>
                <ResultMorphemes morphemes={result.correct_morphemes} />
                <div className="morph-metrics">
                  <span className="morph-metric">
                    Правильность:{' '}
                    <strong>{result.percent}%</strong>
                  </span>
                  <span className="morph-metric">
                    Оценка: <strong>{result.grade} / 5</strong>
                  </span>
                </div>
                {result.feedback && (
                  <p className="morph-feedback">{result.feedback}</p>
                )}
              </div>
            )}
          </>
        ) : (
          <button type="button" className="nav-button" onClick={loadTask}>
            Попробовать снова
          </button>
        )}
      </div>
    </div>
  );
}

export default MorphologyTraining;
