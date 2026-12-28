import React, { useEffect, useMemo, useRef, useState } from 'react';
import ReactDOM from 'react-dom';
import { useParams, Link } from 'react-router-dom';
import SentenceStructure from './SentenceStructure';

// Wraps each word in a span so it can be highlighted on hover (translation popup).
const wrapWordsForGlow = (text) => {
  if (!text) return text;
  return text.split(/(\s+)/).map((part, index) =>
    /\S/.test(part) ? (
      <span key={`gw-${index}`} className="reading-word">
        {part}
      </span>
    ) : (
      <React.Fragment key={`gs-${index}`}>{part}</React.Fragment>
    ),
  );
};

function BookReader() {
  const { id_book } = useParams();
  const apiUrl = process.env.REACT_APP_API_URL;
  const [bookMeta, setBookMeta] = useState(null); // {id_book, book_name, current_paragraph, Min_Paragraph_Number, Max_Paragraph_Number}
  const [startParagraph, setStartParagraph] = useState(null);
  const [paragraphs, setParagraphs] = useState([]); // array of { id_paragraph, sentences[] }
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  // Words under study found in current window of text
  // Map: lowercased word -> { word, transcription, translations }
  const [studyMap, setStudyMap] = useState({});
  
  // Audio player state
  const audioRef = useRef(null);
  const [audioUrl, setAudioUrl] = useState(null);
  const [playerVisible, setPlayerVisible] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [ttsLoading, setTtsLoading] = useState(false);
  // LLM analyze state
  const [llmVisible, setLlmVisible] = useState(false);
  const [llmLoading, setLlmLoading] = useState(false);
  const [llmResult, setLlmResult] = useState(null); // {translation, grammar, idioms, cultural_references}
  const [llmElapsedMs, setLlmElapsedMs] = useState(0);
  const [llmError, setLlmError] = useState(null);
  const [llmStartTs, setLlmStartTs] = useState(null);

  // Sentence structure (spaCy) settings and per-sentence structures for the
  // browser reader. Display preferences are configured on /settings and are
  // separate from the Telegram bot preferences.
  const [structureDisplay, setStructureDisplay] = useState('off');
  const [structureAnalysis, setStructureAnalysis] = useState('off');
  const [structureChunks, setStructureChunks] = useState(false);
  const [clickSelect, setClickSelect] = useState(false);
  const [readingSparkles, setReadingSparkles] = useState(false);
  const [readingHover, setReadingHover] = useState(false);
  const [clickUnderline, setClickUnderline] = useState(false);
  const [clickTts, setClickTts] = useState(false);
  const [popupWordTts, setPopupWordTts] = useState(false);
  const [studyWordsAfterParagraph, setStudyWordsAfterParagraph] =
    useState(false);
  const [russianDialogues, setRussianDialogues] = useState(false);
  // Tuning for the reading effects (configured on /settings).
  const [sparkleCount, setSparkleCount] = useState(2);
  const [sparkleInterval, setSparkleInterval] = useState(5);
  const [sparkleDuration, setSparkleDuration] = useState(1.6);
  const [sparkleBrightness, setSparkleBrightness] = useState(100);
  const [hoverDuration, setHoverDuration] = useState(0.45);
  const [hoverBrightness, setHoverBrightness] = useState(100);
  // Only one sentence can be underlined at a time.
  const [underlinedId, setUnderlinedId] = useState(null);
  // Reading layout prefs (per device, stored in localStorage).
  // contentWidth: max width of the reading block in pixels (bigger = less margin).
  const [contentWidth, setContentWidth] = useState(1200);
  const [fontSize, setFontSize] = useState(1);
  const [structures, setStructures] = useState({}); // id_sentence -> structure
  const [structuresLoading, setStructuresLoading] = useState(false);
  // Popups: analysis (out-of-text explanations) or sentence translation.
  const [popup, setPopup] = useState(null);
  const [translations, setTranslations] = useState({}); // id_sentence -> text
  const [phraseTranslations, setPhraseTranslations] = useState({}); // id -> {phrase: text}
  const [phraseLoading, setPhraseLoading] = useState({}); // id -> bool

  // Derived progress data
  const progressInfo = useMemo(() => {
    if (!bookMeta) return { index: null, total: null, percent: null };
    const min = Number(bookMeta.Min_Paragraph_Number ?? 0);
    const max = Number(bookMeta.Max_Paragraph_Number ?? 0);
    const total = max >= min ? (max - min + 1) : 0;
    const currentAbs = startParagraph != null ? Number(startParagraph) : Number(bookMeta.current_paragraph ?? min);
    if (!total || currentAbs == null) return { index: null, total, percent: null };
    const index = currentAbs >= min && currentAbs <= max ? (currentAbs - min + 1) : Math.max(1, Math.min(total, currentAbs - min + 1));
    const raw = (index / total) * 100;
    const percent = Math.max(0, Math.min(100, raw));
    return { index, total, percent };
  }, [bookMeta, startParagraph]);

  // Selects the text content of the clicked sentence span
  const handleSentenceClick = (e) => {
    try {
      const node = e.currentTarget;
      const selection = window.getSelection && window.getSelection();
      if (!node || !selection) return;
      const range = document.createRange();
      range.selectNodeContents(node);
      selection.removeAllRanges();
      selection.addRange(range);
    } catch (err) {
      // no-op if selection API not available
      // console.warn('Selection failed', err);
    }
  };

  const handleSentenceInteraction = (e, idSentence, text) => {
    if (clickSelect) handleSentenceClick(e);
    if (clickUnderline && idSentence != null) {
      // Toggle: clicking the underlined sentence removes the underline;
      // clicking another sentence moves it there.
      setUnderlinedId((prev) => (prev === idSentence ? null : idSentence));
    }
    if (clickTts && !ttsLoading) playSentenceTTS(text);
  };

  // In the translation popup, clicking a word can speak the whole sentence.
  const handlePopupWordClick = (e) => {
    if (!popupWordTts || !popup) return;
    const target = e.target;
    const wordEl =
      target && target.closest
        ? target.closest('.reading-word, .study-word')
        : null;
    if (!wordEl) return;
    // Do not close the popup on this click.
    e.stopPropagation();
    if (!ttsLoading) playSentenceTTS(popup.text);
  };

  const analyzeSentence = async (sentence) => {
    if (!sentence || sentence.id_sentence == null) return;
    setLlmLoading(true);
    setLlmVisible(true);
    setLlmResult(null);
    setLlmError(null);
    const t0 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
    setLlmStartTs(t0);
    setLlmElapsedMs(0);
    try {
      const res = await fetch(`${apiUrl}/book/sentence/explain`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          accept: 'application/json',
        },
        body: JSON.stringify({ id_sentence: sentence.id_sentence }),
      });
      if (!res.ok) {
        const txt = await res.text();
        throw new Error(`explain failed: ${res.status} ${txt}`);
      }
      const data = await res.json();
      setLlmResult(data.explanation || '');
    } catch (e) {
      console.error(e);
      setLlmError('Не удалось получить объяснение от LLM.');
    } finally {
      const t1 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
      setLlmElapsedMs(Math.max(0, t1 - t0));
      setLlmStartTs(null);
      setLlmLoading(false);
    }
  };

  // Live timer while waiting for LLM
  useEffect(() => {
    if (!llmVisible || llmStartTs == null) return undefined;
    const id = setInterval(() => {
      const now = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
      setLlmElapsedMs(Math.max(0, now - llmStartTs));
    }, 200);
    return () => clearInterval(id);
  }, [llmVisible, llmStartTs]);

  // Fetch structures for the visible window. Display preferences come from the
  // server (browser-specific, configured on /settings) and are returned along
  // with the structures.
  useEffect(() => {
    const loadStructures = async () => {
      if (!paragraphs || !paragraphs.length) {
        setStructures({});
        return;
      }
      setStructuresLoading(true);
      const map = {};
      let serverDisplay = null;
      let serverAnalysis = null;
      let serverChunks = null;
      try {
        for (const p of paragraphs) {
          // eslint-disable-next-line no-await-in-loop
          const res = await fetch(`${apiUrl}/book/paragraph/structures`, {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json', accept: 'application/json' },
            body: JSON.stringify({
              id_book: Number(id_book),
              id_paragraph: p.id_paragraph,
            }),
          });
          if (!res.ok) continue;
          // eslint-disable-next-line no-await-in-loop
          const data = await res.json();
          if (serverDisplay == null && data.display) serverDisplay = data.display;
          if (serverAnalysis == null && data.analysis) serverAnalysis = data.analysis;
          if (serverChunks == null && typeof data.chunks === 'boolean') serverChunks = data.chunks;
          if (typeof data.click_select === 'boolean') {
            setClickSelect(data.click_select);
          }
          if (typeof data.reading_sparkles === 'boolean') {
            setReadingSparkles(data.reading_sparkles);
          } else if (typeof data.reading_effects === 'boolean') {
            setReadingSparkles(data.reading_effects);
          }
          if (typeof data.reading_hover === 'boolean') {
            setReadingHover(data.reading_hover);
          } else if (typeof data.reading_effects === 'boolean') {
            setReadingHover(data.reading_effects);
          }
          if (typeof data.click_underline === 'boolean') {
            setClickUnderline(data.click_underline);
          }
          if (typeof data.click_tts === 'boolean') setClickTts(data.click_tts);
          if (typeof data.popup_word_tts === 'boolean') setPopupWordTts(data.popup_word_tts);
          if (typeof data.study_words_after_paragraph === 'boolean') {
            setStudyWordsAfterParagraph(data.study_words_after_paragraph);
          }
          if (typeof data.russian_dialogues === 'boolean') {
            setRussianDialogues(data.russian_dialogues);
          }
          if (typeof data.sparkle_count === 'number') setSparkleCount(data.sparkle_count);
          if (typeof data.sparkle_interval === 'number') setSparkleInterval(data.sparkle_interval);
          if (typeof data.sparkle_duration === 'number') setSparkleDuration(data.sparkle_duration);
          if (typeof data.sparkle_brightness === 'number') setSparkleBrightness(data.sparkle_brightness);
          if (typeof data.hover_duration === 'number') setHoverDuration(data.hover_duration);
          if (typeof data.hover_brightness === 'number') setHoverBrightness(data.hover_brightness);
          Object.entries(data.structures || {}).forEach(([key, value]) => {
            map[Number(key)] = value;
          });
        }
        if (serverDisplay != null) setStructureDisplay(serverDisplay);
        if (serverAnalysis != null) setStructureAnalysis(serverAnalysis);
        if (serverChunks != null) setStructureChunks(serverChunks);
        setStructures(map);
      } catch (e) {
        console.warn('Failed to load structures', e);
      } finally {
        setStructuresLoading(false);
      }
    };
    loadStructures();
  }, [paragraphs, apiUrl, id_book]);

  // Expose effect tuning as CSS custom properties (used by sparkle/hover CSS).
  useEffect(() => {
    if (typeof document === 'undefined') return undefined;
    const root = document.documentElement;
    const sparkleScale = Math.max(10, Math.min(100, sparkleBrightness)) / 100;
    const hoverScale = Math.max(10, Math.min(100, hoverBrightness)) / 100;
    root.style.setProperty('--sparkle-a1', String((0.95 * sparkleScale).toFixed(3)));
    root.style.setProperty('--sparkle-a2', String((0.5 * sparkleScale).toFixed(3)));
    root.style.setProperty('--sparkle-duration', `${sparkleDuration}s`);
    root.style.setProperty('--hover-a1', String((0.55 * hoverScale).toFixed(3)));
    root.style.setProperty('--hover-a2', String((0.35 * hoverScale).toFixed(3)));
    root.style.setProperty('--hover-duration', `${hoverDuration}s`);
    return () => {
      root.style.removeProperty('--sparkle-a1');
      root.style.removeProperty('--sparkle-a2');
      root.style.removeProperty('--sparkle-duration');
      root.style.removeProperty('--hover-a1');
      root.style.removeProperty('--hover-a2');
      root.style.removeProperty('--hover-duration');
    };
  }, [sparkleBrightness, sparkleDuration, hoverBrightness, hoverDuration]);

  // Occasional sparkle on random words (disabled for reduced motion)
  // and only when sparkles are enabled in settings. Words are
  // staggered within the interval so they never flash all at once.
  useEffect(() => {
    if (!readingSparkles) return undefined;
    if (typeof window === 'undefined' || !paragraphs.length) return undefined;
    const reduceMotion =
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduceMotion) return undefined;

    let alive = true;
    const timeouts = new Set();
    const later = (fn, ms) => {
      const id = window.setTimeout(() => {
        timeouts.delete(id);
        if (alive) fn();
      }, ms);
      timeouts.add(id);
    };

    const flashWord = () => {
      const words = document.querySelectorAll('.reading-area .reading-word');
      if (!words.length) return;
      const el = words[Math.floor(Math.random() * words.length)];
      if (!el || el.classList.contains('reader-sparkle')) return;
      el.classList.add('reader-sparkle');
      later(
        () => el.classList.remove('reader-sparkle'),
        Math.max(200, sparkleDuration * 1000),
      );
    };

    const base = Math.max(0.5, sparkleInterval) * 1000;
    const schedule = () => {
      if (!alive) return;
      const count = Math.max(1, Math.round(sparkleCount));
      // Give every word its own random slot inside the interval.
      const spread = base * 0.8;
      const slot = spread / count;
      for (let i = 0; i < count; i += 1) {
        later(flashWord, slot * i + Math.random() * slot);
      }
      later(schedule, base * (0.8 + Math.random() * 0.4));
    };

    later(schedule, base * (0.3 + Math.random() * 0.7));
    return () => {
      alive = false;
      timeouts.forEach((id) => window.clearTimeout(id));
      timeouts.clear();
    };
  }, [paragraphs, readingSparkles, sparkleCount, sparkleInterval, sparkleDuration]);

  const openTranslation = async (sentence) => {
    const id = sentence.id_sentence;
    const cached = translations[id];
    setPopup({
      type: 'translation',
      sentenceId: id,
      text: sentence.sentence,
      loading: !cached,
      translation: cached || null,
      error: null,
    });

    // Table+translation: pull phrase translations lazily, only for this
    // sentence, instead of translating the whole paragraph up front.
    const cachedPhrases = phraseTranslations[id];
    const hasPhrases =
      cachedPhrases && Object.keys(cachedPhrases).length > 0;
    if (structureAnalysis === 'table_full' && !hasPhrases) {
      const structure = structures[id];
      const phrases = (structure?.phrases || [])
        .map((item) => (item.text || '').trim())
        .filter(Boolean);
      if (phrases.length) {
        setPhraseLoading((prev) => ({ ...prev, [id]: true }));
        fetch(`${apiUrl}/book/sentence/phrase-translations`, {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            accept: 'application/json',
          },
          body: JSON.stringify({ id_sentence: id, phrases }),
        })
          .then((res) => (res.ok ? res.json() : null))
          .then((data) => {
            const translations = data?.translations;
            if (translations && Object.keys(translations).length) {
              setPhraseTranslations((prev) => ({
                ...prev,
                [id]: translations,
              }));
            }
          })
          .catch((e) => console.warn('phrase translations failed', e))
          .finally(() =>
            setPhraseLoading((prev) => ({ ...prev, [id]: false })),
          );
      }
    }

    if (cached) return;
    try {
      const res = await fetch(`${apiUrl}/book/sentence/translation`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', accept: 'application/json' },
        body: JSON.stringify({ id_sentence: id }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      setTranslations((prev) => ({ ...prev, [id]: data.translation }));
      setPopup((prev) => (
        prev && prev.sentenceId === id && prev.type === 'translation'
          ? { ...prev, loading: false, translation: data.translation, error: null }
          : prev
      ));
    } catch (e) {
      console.error('translation failed', e);
      setPopup((prev) => (
        prev && prev.sentenceId === id && prev.type === 'translation'
          ? { ...prev, loading: false, error: 'Не удалось получить перевод.' }
          : prev
      ));
    }
  };

  const closePopup = () => setPopup(null);

  // Layout preferences are per device: persisted in localStorage.
  useEffect(() => {
    try {
      const width = parseFloat(localStorage.getItem('readerContentWidth'));
      const size = parseFloat(localStorage.getItem('readerFontSize'));
      if (Number.isFinite(width)) setContentWidth(width);
      if (Number.isFinite(size)) setFontSize(size);
    } catch (e) {
      console.warn('Failed to read reader prefs', e);
    }
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem('readerContentWidth', String(contentWidth));
    } catch (e) {
      console.warn('Failed to save reader width', e);
    }
  }, [contentWidth]);

  useEffect(() => {
    try {
      localStorage.setItem('readerFontSize', String(fontSize));
    } catch (e) {
      console.warn('Failed to save reader font size', e);
    }
  }, [fontSize]);

  // Wider/narrower reading block relative to the browser edges by adjusting the
  // <main> max-width; restored when leaving the reader.
  useEffect(() => {
    if (typeof document === 'undefined') return undefined;
    const mainEl = document.querySelector('main');
    if (!mainEl) return undefined;
    const previous = mainEl.style.maxWidth;
    mainEl.style.maxWidth = `${contentWidth}px`;
    return () => {
      mainEl.style.maxWidth = previous;
    };
  }, [contentWidth]);

  const clampInt = (value, min, max) =>
    Math.min(max, Math.max(min, Math.round(value)));
  const clampFloat = (value, min, max) =>
    Math.min(max, Math.max(min, Math.round(value * 10) / 10));
  const changeContentWidth = (delta) =>
    setContentWidth((value) => clampInt(value + delta, 600, 2400));
  const changeFontSize = (delta) =>
    setFontSize((value) => clampFloat(value + delta, 0.8, 2));

  useEffect(() => {
    if (!popup) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') setPopup(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [popup]);

  const cleanupAudioUrl = () => {
    if (audioUrl) {
      URL.revokeObjectURL(audioUrl);
    }
    setAudioUrl(null);
  };

  const stopAudio = () => {
    try {
      const el = audioRef.current;
      if (el) {
        el.pause();
        el.currentTime = 0;
      }
    } catch (e) {
      // ignore
    }
    setIsPlaying(false);
    setIsPaused(false);
    setPlayerVisible(false);
    cleanupAudioUrl();
  };

  const pauseAudio = () => {
    try {
      const el = audioRef.current;
      if (el) {
        el.pause();
        setIsPaused(true);
        setIsPlaying(false);
      }
    } catch (e) {
      // ignore
    }
  };

  const resumeAudio = async () => {
    try {
      const el = audioRef.current;
      if (el) {
        await el.play();
        setIsPaused(false);
        setIsPlaying(true);
      }
    } catch (e) {
      // ignore
    }
  };

  const playSentenceTTS = async (text) => {
    if (!text) return;
    setTtsLoading(true);
    setPlayerVisible(true);
    setIsPlaying(false);
    setIsPaused(false);
    try {
      // Request TTS from backend
      const res = await fetch(`${apiUrl}/text_to_speech`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          accept: 'audio/mpeg',
        },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) {
        const t = await res.text();
        throw new Error(`TTS failed: ${res.status} ${t}`);
      }
      const blob = await res.blob();
      // Ensure it's mp3
      const playable = blob.type ? blob : new Blob([blob], { type: 'audio/mpeg' });
      const url = URL.createObjectURL(playable);
      cleanupAudioUrl();
      setAudioUrl(url);
      const el = audioRef.current;
      if (el) {
        el.src = url;
        // Attach end handler
        el.onended = () => {
          setIsPlaying(false);
          setIsPaused(false);
          setPlayerVisible(false);
          cleanupAudioUrl();
        };
        await el.play();
        setIsPlaying(true);
        setIsPaused(false);
      }
    } catch (e) {
      console.error(e);
      setPlayerVisible(false);
      alert('Не удалось выполнить озвучку предложения.');
    } finally {
      setTtsLoading(false);
    }
  };

  // Fetch meta including current position
  useEffect(() => {
    const fetchMeta = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${apiUrl}/book?book_id=${id_book}`, { credentials: 'include' });
        if (!res.ok) throw new Error('Failed to load book info');
        const data = await res.json();
        setBookMeta(data);
        const initial = Number(data?.current_paragraph) || Number(data?.Min_Paragraph_Number);
        setStartParagraph(initial);
      } catch (e) {
        console.error(e);
        setError(e.message);
      } finally {
        setLoading(false);
      }
    };
    fetchMeta();
  }, [apiUrl, id_book]);

  // Helper to fetch one paragraph and sort sentences by id_sentence
  const fetchParagraph = async (id_paragraph) => {
    const res = await fetch(`${apiUrl}/book/paragraph?id_book=${id_book}&id_paragraph=${id_paragraph}`, { credentials: 'include' });
    if (!res.ok) throw new Error(`Failed to load paragraph ${id_paragraph}`);
    const data = await res.json();
    const sorted = Array.isArray(data) ? [...data].sort((a, b) => (a.id_sentence || 0) - (b.id_sentence || 0)) : [];
    return { id_paragraph: Number(id_paragraph), sentences: sorted };
  };

  // Load 5 paragraphs window starting at startParagraph
  useEffect(() => {
    const loadWindow = async () => {
      if (!bookMeta || startParagraph == null) return;
      setLoading(true);
      setError(null);
      try {
        const start = Math.max(bookMeta.Min_Paragraph_Number, startParagraph);
        const endExclusive = Math.min(start + 5, bookMeta.Max_Paragraph_Number + 1);
        const ids = [];
        for (let p = start; p < endExclusive; p++) ids.push(p);
        const results = [];
        for (const pid of ids) {
          // sequential to keep it simple and avoid overloading API
          // could be parallelized if backend supports
          // eslint-disable-next-line no-await-in-loop
          const para = await fetchParagraph(pid);
          results.push(para);
        }
        setParagraphs(results);
      } catch (e) {
        console.error(e);
        setError(e.message);
      } finally {
        setLoading(false);
      }
    };
    loadWindow();
  }, [bookMeta, startParagraph]);

  // After paragraphs are loaded, fetch words-under-study present in the text
  useEffect(() => {
    const fetchStudyWords = async () => {
      try {
        if (!paragraphs || paragraphs.length === 0) {
          setStudyMap({});
          return;
        }
        // Concatenate visible text (limit size to be safe)
        const text = paragraphs
          .flatMap((p) => (p.sentences || []).map((s) => s.sentence || ''))
          .join(' ')
          .slice(0, 200000);
        if (!text.trim()) {
          setStudyMap({});
          return;
        }
        const res = await fetch(`${apiUrl}/syllables/in_text`, {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json', accept: 'application/json' },
          body: JSON.stringify({ text }),
        });
        if (!res.ok) {
          // don't block reading
          console.warn('Failed to fetch syllables/in_text', res.status);
          setStudyMap({});
          return;
        }
        const list = await res.json();
        // Build lookup map by lowercased word
        const map = {};
        (list || []).forEach((it) => {
          if (it && it.word) {
            const key = String(it.word).toLowerCase();
            map[key] = { word: it.word, transcription: it.transcription, translations: it.translations };
          }
        });
        setStudyMap(map);
      } catch (e) {
        console.warn('syllables/in_text error', e);
        setStudyMap({});
      }
    };
    fetchStudyWords();
  }, [paragraphs, apiUrl]);

  const getStudyWordsForText = (text) => {
    if (!text || !studyMap) return [];
    const tokens = String(text).toLowerCase().match(/[\p{L}\p{N}_'-]+/gu) || [];
    const seen = new Set();
    const found = [];
    tokens.forEach((token) => {
      if (seen.has(token)) return;
      const info = studyMap[token];
      if (info) {
        seen.add(token);
        found.push(info);
      }
    });
    return found;
  };

  const getStudyWordsForParagraph = (paragraph) => {
    if (!paragraph) return [];
    const text = (paragraph.sentences || [])
      .map((s) => s.sentence || '')
      .join(' ');
    return getStudyWordsForText(text);
  };

  // Helpers to highlight study words in a sentence
  const escapeRegex = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const renderSentence = (text, keyPrefix = '', opts = {}) => {
    const glow = !!opts.glow;
    if (!text) return null;
    const words = Object.keys(studyMap || {});
    if (!words.length && !glow) return text;
    // Build regex to match any of the study words with unicode letter boundaries
    const patterns = words
      .sort((a, b) => b.length - a.length)
      .map((w) => escapeRegex(w));
    // Fallback to simple word boundary. Note: \b is imperfect for non-latin, but acceptable here.
    const re = patterns.length ? new RegExp(`(${patterns.join('|')})`, 'gi') : null;
    const out = [];
    const pushPlain = (slice, key) => {
      if (!slice) return;
      if (glow) {
        out.push(
          <React.Fragment key={`${keyPrefix}${key}`}>
            {wrapWordsForGlow(slice)}
          </React.Fragment>,
        );
      } else {
        out.push(slice);
      }
    };
    let lastIndex = 0;
    let idx = 0;
    let m;
    while (re && (m = re.exec(text)) !== null) {
      const start = m.index;
      const end = start + m[0].length;
      if (start > lastIndex) {
        pushPlain(text.slice(lastIndex, start), `p-${idx}`);
      }
      const raw = m[0];
      const key = String(raw).toLowerCase();
      const info = studyMap[key] || studyMap[String(m[1] || '').toLowerCase()];
      const title = [info?.translations || '', info?.transcription ? ` [${info.transcription}]` : '']
        .join('')
        .trim();
      out.push(
        <span
          key={`${keyPrefix}hl-${idx}-${start}`}
          className={glow ? 'study-word reading-word' : 'study-word'}
          title={title || undefined}
          style={{ color: '#fff3cd' }}
        >
          {raw}
        </span>
      );
      idx += 1;
      lastIndex = end;
    }
    if (lastIndex < text.length) pushPlain(text.slice(lastIndex), `p-end`);
    return out;
  };

  const atStart = useMemo(() => {
    if (!bookMeta || startParagraph == null) return true;
    return startParagraph <= bookMeta.Min_Paragraph_Number;
  }, [bookMeta, startParagraph]);

  const atEnd = useMemo(() => {
    if (!bookMeta || startParagraph == null) return false;
    return startParagraph + 5 > bookMeta.Max_Paragraph_Number;
  }, [bookMeta, startParagraph]);

  // Ensure the page scrolls to the top whenever the reading window changes
  useEffect(() => {
    try {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
      if (typeof window !== 'undefined' && window.scrollTo) window.scrollTo(0, 0);
    }
  }, [startParagraph]);

  // Refresh only lightweight stats (e.g., paragraphs_read_24h) after saving position
  const refreshBookStats = async () => {
    try {
      const res = await fetch(`${apiUrl}/book?book_id=${id_book}`, { credentials: 'include' });
      if (!res.ok) return;
      const data = await res.json();
      setBookMeta((prev) => ({
        ...(prev || {}),
        // keep previous known fields, but refresh dynamic stats
        paragraphs_read_24h: data?.paragraphs_read_24h ?? prev?.paragraphs_read_24h,
        Min_Paragraph_Number: data?.Min_Paragraph_Number ?? prev?.Min_Paragraph_Number,
        Max_Paragraph_Number: data?.Max_Paragraph_Number ?? prev?.Max_Paragraph_Number,
        // optionally sync current_paragraph from server if needed
        current_paragraph: data?.current_paragraph ?? prev?.current_paragraph,
      }));
    } catch (_) {
      // ignore silent refresh errors
    }
  };

  const savePosition = async (newStart) => {
    try {
      setSaving(true);
      const res = await fetch(`${apiUrl}/book/paragraph`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          accept: 'application/json',
        },
        body: JSON.stringify({ id_book: Number(id_book), id_new_paragraph: Number(newStart) }),
      });
      if (!res.ok) {
        // Don't block UI, but log error
        const txt = await res.text();
        console.error('Failed to save position', res.status, txt);
      } else {
        // After a successful save, refresh stats so the 24h counter updates without full reload
        refreshBookStats();
      }
    } catch (e) {
      console.error('Error saving position', e);
    } finally {
      setSaving(false);
    }
  };

  const goPrev = async () => {
    if (!bookMeta || startParagraph == null) return;
    const newStart = Math.max(bookMeta.Min_Paragraph_Number, startParagraph - 5);
    setStartParagraph(newStart);
    savePosition(newStart);
    try {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
      if (typeof window !== 'undefined' && window.scrollTo) window.scrollTo(0, 0);
    }
  };
  const goNext = async () => {
    if (!bookMeta || startParagraph == null) return;
    const newStart = Math.min(bookMeta.Max_Paragraph_Number, startParagraph + 5);
    setStartParagraph(newStart);
    savePosition(newStart);
    try {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
      // Fallback in non-browser environments
      if (typeof window !== 'undefined' && window.scrollTo) window.scrollTo(0, 0);
    }
  };

  // Colour LLM explanation: English runs in one colour, everything else in
  // another. Used for the 🧠 explain panel.
  const ENGLISH_RUN = /[A-Za-z][A-Za-z'’-]*(?:\s+[A-Za-z][A-Za-z'’-]*)*/g;

  const coloredSegments = (value, prefix) => {
    if (!value) return value;
    const nodes = [];
    let last = 0;
    let idx = 0;
    const re = new RegExp(ENGLISH_RUN.source, 'g');
    let match;
    while ((match = re.exec(value)) !== null) {
      if (match.index > last) {
        nodes.push(
          <span key={`${prefix}-ru-${idx}`} className="llm-ru">
            {value.slice(last, match.index)}
          </span>
        );
      }
      nodes.push(
        <span key={`${prefix}-en-${idx}`} className="llm-en">
          {match[0]}
        </span>
      );
      last = match.index + match[0].length;
      idx += 1;
    }
    if (last < value.length) {
      nodes.push(
        <span key={`${prefix}-ru-tail`} className="llm-ru">
          {value.slice(last)}
        </span>
      );
    }
    return nodes.length ? nodes : value;
  };

  const renderExplanation = (value) => {
    const lines = String(value || '').split(/\r?\n/);
    const out = [];
    let bullets = [];
    let bulletGroup = 0;
    const flushBullets = () => {
      if (bullets.length) {
        out.push(
          <ul key={`ul-${bulletGroup}`} className="llm-bullets">
            {bullets}
          </ul>
        );
        bullets = [];
        bulletGroup += 1;
      }
    };

    lines.forEach((raw, index) => {
      let line = raw.trim();
      if (!line) return;
      // Strip accidental Markdown from the model output.
      line = line.replace(/^#{1,6}\s*/, '');
      line = line.replace(/^\*\*(.+)\*\*$/, '$1');
      line = line.replace(/^__(.+)__$/, '$1');

      const bullet = line.match(/^(?:[-•*]|\d+[.)])\s+(.*)$/);
      if (bullet) {
        const content = bullet[1];
        const colon = content.indexOf(':');
        let label = null;
        let rest = content;
        if (colon > 0 && colon <= 60) {
          label = content.slice(0, colon + 1);
          rest = content.slice(colon + 1);
        }
        bullets.push(
          <li key={`li-${index}`} className="llm-bullet">
            {label && (
              <strong className="llm-bullet-label">
                {coloredSegments(label, `l-${index}`)}
              </strong>
            )}
            {coloredSegments(rest, `r-${index}`)}
          </li>
        );
        return;
      }

      flushBullets();

      if (line.endsWith(':') && line.length <= 80) {
        out.push(
          <div key={`h-${index}`} className="llm-heading-line">
            {line}
          </div>
        );
        return;
      }

      out.push(
        <p key={`p-${index}`} className="llm-paragraph">
          {coloredSegments(line, `p-${index}`)}
        </p>
      );
    });

    flushBullets();
    return out;
  };

  if (loading && !bookMeta) {
    return (
      <div className="container mt-4 text-center">
        <div className="spinner-border text-primary" role="status">
          <span className="visually-hidden">Loading...</span>
        </div>
        <p className="mt-2">Loading book...</p>
      </div>
    );
  }

  if (error) {
    return <div className="container mt-4 alert alert-danger">Error: {error}</div>;
  }

  const popupStructure = popup
    ? (structures[popup.sentenceId] || popup.structure)
    : null;
  const popupDecorate =
    Boolean(popupStructure) && (structureDisplay !== 'off' || structureChunks);
  const popupPhraseMap = popup ? phraseTranslations[popup.sentenceId] : null;
  const popupHasPhrases =
    popupPhraseMap && Object.keys(popupPhraseMap).length > 0;
  const popupPhraseLoading = popup
    ? Boolean(phraseLoading[popup.sentenceId])
    : false;
  const popupAnalysisStructure =
    popupStructure && popupPhraseMap
      ? {
          ...popupStructure,
          phrases: (popupStructure.phrases || []).map((item) => ({
            ...item,
            translation:
              popupPhraseMap[(item.text || '').trim()] ||
              item.translation ||
              '',
          })),
        }
      : popupStructure;
  const popupStudyWords =
    popup && popup.type !== 'syllable' ? getStudyWordsForText(popup.text) : [];

  // Per-sentence action buttons scale with the reading text size.
  const actionButtonStyle = {
    verticalAlign: 'baseline',
    textDecoration: 'none',
    fontSize: `${fontSize}rem`,
    lineHeight: 1.5,
    padding: '0 0.15em',
  };

  return (
    <div className="container mt-4" style={{ maxWidth: '100%' }}>
      <div className="row align-items-center mb-3">
        <div className="col-auto">
          <h2 className="mb-0">{bookMeta?.book_name || 'Book'}</h2>
        </div>
        <div className="col text-center">
          {progressInfo && progressInfo.total ? (
            <span className="text-warning opacity-75">
              {progressInfo.percent != null ? Math.round(progressInfo.percent) : 0}% · {progressInfo.index ?? '-'} / {progressInfo.total}
              {typeof bookMeta?.paragraphs_read_24h === 'number' ? ` · ${bookMeta.paragraphs_read_24h}` : ''}
            </span>
          ) : (
            <span className="text-warning opacity-75"> - % · - / -</span>
          )}
        </div>
        <div className="col-auto">
          <Link to="/books" className="btn btn-outline-secondary">← Back to Books</Link>
        </div>
      </div>

      <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
        <button className="btn btn-outline-primary" onClick={goPrev} disabled={atStart || loading}>
          ◀ 5
        </button>
        <button className="btn btn-outline-primary" onClick={goNext} disabled={atEnd || loading}>
          5 ▶
        </button>
        {saving && <span className="text-muted ms-2">Saving position...</span>}

        <span className="reader-controls-label ms-3">Поля:</span>
        <div className="btn-group btn-group-sm" role="group" aria-label="Внешние поля">
          <button
            type="button"
            className="btn btn-outline-secondary"
            onClick={() => changeContentWidth(80)}
            disabled={contentWidth >= 2400}
            title="Меньше полей (шире текст)"
          >
            −
          </button>
          <button
            type="button"
            className="btn btn-outline-secondary"
            onClick={() => changeContentWidth(-80)}
            disabled={contentWidth <= 600}
            title="Больше полей (уже текст)"
          >
            +
          </button>
        </div>

        <span className="reader-controls-label ms-3">Текст:</span>
        <div className="btn-group btn-group-sm" role="group" aria-label="Размер текста">
          <button
            type="button"
            className="btn btn-outline-secondary"
            onClick={() => changeFontSize(-0.1)}
            disabled={fontSize <= 0.8}
            title="Меньше текст"
          >
            −
          </button>
          <button
            type="button"
            className="btn btn-outline-secondary"
            onClick={() => changeFontSize(0.1)}
            disabled={fontSize >= 2}
            title="Больше текст"
          >
            +
          </button>
        </div>

        {structuresLoading && (
          <span className="reader-loading-label ms-2">Разбор…</span>
        )}
      </div>

      {loading && bookMeta && (
        <div className="text-muted mb-2">Loading paragraphs...</div>
      )}

      <div
        className={`reading-area${
          readingSparkles ? ' reading-sparkles' : ''
        }${readingHover ? ' reading-hover' : ''}`}
      >
        {paragraphs.map((p) => {
          const paragraphStudyWords = studyWordsAfterParagraph
            ? getStudyWordsForParagraph(p)
            : [];
          return (
          <React.Fragment key={p.id_paragraph}>
          <div className="card mb-3">
            <div className="card-body">
              <p style={{ whiteSpace: 'pre-wrap', textAlign: 'justify', marginBottom: 0 }}>
                {p.sentences.map((s, idx) => {
                  const structure = structures[s.id_sentence];
                  const decorate = Boolean(structure) && (structureDisplay !== 'off' || structureChunks);
                  const sentenceText = decorate ? (structure.sentence || '') : (s.sentence || '');
                  const isDialogue = russianDialogues && /^—/.test(sentenceText.trimStart());
                  return (
                    <React.Fragment key={idx}>
                      {idx > 0 && (isDialogue ? '\n' : ' ')}
                      <span
                        onClick={
                          clickSelect || clickUnderline || clickTts
                            ? (e) => handleSentenceInteraction(e, s.id_sentence, s.sentence)
                            : undefined
                        }
                        className={
                          underlinedId === s.id_sentence ? 'sentence-clicked' : undefined
                        }
                        style={{
                          cursor: clickSelect || clickUnderline || clickTts ? 'pointer' : 'text',
                          fontSize: `${fontSize}rem`,
                        }}
                      >
                        {decorate ? (
                          <SentenceStructure
                            structure={structure}
                            display={structureDisplay}
                            chunks={structureChunks}
                            view="inline"
                            sparkleWords={readingSparkles || readingHover}
                          />
                        ) : (
                          renderSentence(s.sentence, `${p.id_paragraph}-${idx}-`)
                        )}
                      </span>
                      {!clickTts && (
                        <button
                          type="button"
                          className="btn btn-link btn-sm p-0 ms-1 align-baseline"
                          title="Озвучить предложение"
                          onClick={() => playSentenceTTS(s.sentence)}
                          disabled={ttsLoading}
                          style={actionButtonStyle}
                        >
                          {ttsLoading ? '…' : '🔊'}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-link btn-sm p-0 ms-1 align-baseline"
                        title="Перевод предложения"
                        onClick={() => openTranslation(s)}
                        style={actionButtonStyle}
                      >
                        🌐
                      </button>
                      <button
                        type="button"
                        className="btn btn-link btn-sm p-0 ms-1 align-baseline"
                        title="Объяснить предложение (LLM)"
                        onClick={() => analyzeSentence(s)}
                        disabled={llmLoading}
                        style={actionButtonStyle}
                      >
                        {llmLoading ? '…' : '🧠'}
                      </button>
                    </React.Fragment>
                  );
                })}
              </p>
            </div>
          </div>
          {paragraphStudyWords.length > 0 && (
            <div className="study-words-after-paragraph">
              <div className="study-words-after-list">
                {paragraphStudyWords.map((word) => (
                  <span
                    key={String(word.word || '').toLowerCase()}
                    className="study-words-after-item"
                  >
                    <strong>{word.word}</strong>
                    {word.transcription ? (
                      <span className="study-word-transcription">
                        {' '}[{word.transcription}]
                      </span>
                    ) : null}
                    {word.translations ? (
                      <span className="study-word-translation">
                        {' — '}{word.translations}
                      </span>
                    ) : null}
                  </span>
                ))}
              </div>
            </div>
          )}
          </React.Fragment>
          );
        })}
        {paragraphs.length === 0 && !loading && (
          <div className="alert alert-info">Нет абзацев для отображения.</div>
        )}
      </div>

      <div className="d-flex gap-2 mt-3">
        <button className="btn btn-outline-primary" onClick={goPrev} disabled={atStart || loading}>
          ◀ 5
        </button>
        <button className="btn btn-outline-primary" onClick={goNext} disabled={atEnd || loading}>
          5 ▶
        </button>
      </div>
      {/* Hidden audio element */}
      <audio ref={audioRef} style={{ display: 'none' }} />

      {/* Bottom floating control panel */}
      {playerVisible && (
        <div
          className="shadow bg-light border-top"
          style={{ position: 'fixed', left: 0, right: 0, bottom: 0, zIndex: 1050 }}
        >
          <div className="container py-2 d-flex align-items-center justify-content-between">
            <div className="d-flex align-items-center gap-2">
              <strong className="me-2" style={{ color: '#adb5bd' }}>Воспроизведение</strong>
              {ttsLoading && <span className="text-muted" style={{ color: '#ced4da' }}>Загрузка аудио…</span>}
            </div>
            <div className="btn-group">
              <button className="btn btn-outline-danger btn-sm" onClick={stopAudio} title="Стоп" aria-label="Стоп">⏹️</button>
              <button className="btn btn-outline-secondary btn-sm" onClick={pauseAudio} disabled={!isPlaying} title="Пауза" aria-label="Пауза">⏸️</button>
              <button className="btn btn-outline-primary btn-sm" onClick={resumeAudio} disabled={!isPaused} title="Продолжить" aria-label="Продолжить">▶️</button>
            </div>
          </div>
        </div>
      )}

      {/* Bottom LLM panel via portal (dark theme) */}
      {llmVisible && typeof document !== 'undefined' && ReactDOM.createPortal(
        (
          <div
            className="shadow border-top"
            style={{ position: 'fixed', left: 0, right: 0, bottom: 0, zIndex: 200000, maxHeight: '40vh', overflowY: 'auto', backgroundColor: '#121212', color: '#f8f9fa', borderTopColor: '#343a40' }}
          >
            <div className="container py-2" style={{ textAlign: 'left', fontSize: `${fontSize}rem` }}>
              <div className="d-flex justify-content-between align-items-center mb-2">
                <div className="d-flex align-items-center gap-2">
                  <strong style={{ color: '#e9ecef' }}>Объяснение LLM</strong>
                  <span className="opacity-75" style={{ fontSize: '0.9em', color: '#ced4da' }}>
                    Время: {(llmElapsedMs / 1000).toFixed(2)} с
                  </span>
                </div>
                <button className="btn btn-sm btn-outline-light" onClick={() => { setLlmVisible(false); setLlmStartTs(null); }} aria-label="Закрыть">✖</button>
              </div>
              {llmLoading && (
                <div className="opacity-75" style={{ color: '#ced4da' }}>Запрос к модели…</div>
              )}
              {llmError && (
                <div className="alert alert-danger py-1 mb-2">{llmError}</div>
              )}
              {llmResult && (
                <div className="llm-result llm-panel llm-explanation">
                  {renderExplanation(llmResult)}
                </div>
              )}
            </div>
          </div>
        ),
        document.body
      )}

      {/* Sentence popups: structure analysis and translation */}
      {popup && typeof document !== 'undefined' && ReactDOM.createPortal(
        (
          <div className="reader-modal-backdrop" onClick={closePopup}>
            <div
              className="reader-modal"
              onClick={closePopup}
              style={{ fontSize: `${fontSize}rem` }}
            >
              <div className="reader-modal-head">
                <strong>Перевод</strong>
                <div className="reader-modal-actions">
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-light reader-modal-close"
                    onClick={(event) => {
                      event.stopPropagation();
                      playSentenceTTS(popup.text);
                    }}
                    disabled={ttsLoading}
                    title="Озвучить предложение"
                    aria-label="Озвучить"
                    style={popupWordTts ? { display: 'none' } : undefined}
                  >
                    {ttsLoading ? '…' : '🔊'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-light reader-modal-close"
                    onClick={(event) => {
                      event.stopPropagation();
                      const target = {
                        id_sentence: popup.sentenceId,
                        sentence: popup.text,
                      };
                      setPopup(null);
                      analyzeSentence(target);
                    }}
                    disabled={llmLoading}
                    title="Объяснить предложение (LLM)"
                    aria-label="Объяснить"
                  >
                    {llmLoading ? '…' : '🧠'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-light reader-modal-close"
                    onClick={(event) => {
                      event.stopPropagation();
                      closePopup();
                    }}
                    aria-label="Закрыть"
                  >
                    ✖
                  </button>
                </div>
              </div>
              <div className="reader-modal-structure" onClick={handlePopupWordClick}>
                {popupDecorate ? (
                  <SentenceStructure
                    structure={popupStructure}
                    display={structureDisplay}
                    chunks={structureChunks}
                    view="text"
                    sparkleWords
                    studyMap={studyMap}
                  />
                ) : (
                  <p className="reader-modal-sentence">
                    {renderSentence(popup.text, 'popup-', { glow: true })}
                  </p>
                )}
              </div>
              {popup.loading ? (
                <div className="reader-modal-empty">Переводим…</div>
              ) : popup.error ? (
                <div className="alert alert-danger py-1 mb-0">{popup.error}</div>
              ) : (
                <p className="reader-modal-translation">{popup.translation || '—'}</p>
              )}
              {popupStudyWords.length > 0 && (
                <div className="study-words-after-paragraph">
                  <div className="study-words-after-list">
                    {popupStudyWords.map((word) => (
                      <span
                        key={String(word.word || '').toLowerCase()}
                        className="study-words-after-item"
                      >
                        <strong>{word.word}</strong>
                        {word.transcription ? (
                          <span className="study-word-transcription">
                            {' '}[{word.transcription}]
                          </span>
                        ) : null}
                        {word.translations ? (
                          <span className="study-word-translation">
                            {' — '}{word.translations}
                          </span>
                        ) : null}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {structureAnalysis !== 'off' && popupStructure && (
                <div className="reader-modal-analysis">
                  {structureAnalysis === 'table_full' && !popupHasPhrases ? (
                    <div className="reader-modal-empty">
                      {popupPhraseLoading
                        ? 'Перевод фраз…'
                        : 'Не удалось перевести фразы.'}
                    </div>
                  ) : (
                    <SentenceStructure
                      structure={popupAnalysisStructure}
                      display={structureAnalysis}
                      chunks={structureChunks}
                      view="analysis"
                    />
                  )}
                </div>
              )}
            </div>
          </div>
        ),
        document.body
      )}

      {/* Bottom spacer to allow extra scroll and space for context menus */}
      <div aria-hidden="true" style={{ height: llmVisible || playerVisible ? '140px' : '100vh' }} />
    </div>
  );
}

export default BookReader;
