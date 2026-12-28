import { h } from '../core/dom.js';
import { createSentenceStructure } from '../components/sentence-structure.js';

const WEB_INLINE_LABELS = { colors: 'Цвета', emoji: 'Метки', marks: 'Акценты' };

function structurePreview({ structure, display, analysis, chunks, label }) {
  if (!structure) return null;
  return h('div', { className: 'structure-preview' },
    h('p', { className: 'settings-hint' }, label),
    display !== 'off' || chunks
      ? createSentenceStructure({ structure, display, chunks, view: 'text' })
      : h('p', { className: 'structure-sentence' }, structure.sentence),
    analysis !== 'off'
      ? createSentenceStructure({ structure, display: analysis, view: 'analysis' })
      : null,
  );
}

function buildTelegramSection(state, actions, user) {
  const children = [h('h3', null, 'Telegram')];
  if (state.loading) {
    children.push(h('p', null, 'Загрузка…'));
  } else if (state.link?.linked) {
    const link = state.link;
    children.push(
      h('p', { className: 'settings-row' }, h('span', { className: 'settings-label' }, 'Статус'), h('span', { className: 'settings-ok' }, 'Привязан')),
      h('p', { className: 'settings-row' }, h('span', { className: 'settings-label' }, 'Аккаунт'),
        h('span', null, link.telegram_username ? `@${link.telegram_username}` : (link.telegram_first_name || 'Telegram'))),
      link.linked_at ? h('p', { className: 'settings-row' },
        h('span', { className: 'settings-label' }, 'Привязан'),
        h('span', null, new Date(link.linked_at).toLocaleString())) : null,
      h('button', { type: 'button', className: 'nav-button secondary', disabled: state.unlinking, onclick: actions.unlink },
        state.unlinking ? 'Отвязываем…' : 'Отвязать Telegram'),
    );
  } else {
    children.push(h('p', { className: 'settings-hint' },
      'Привяжите Telegram, чтобы читать книги в боте: он будет присылать абзацы текста с подсветкой слов и озвучкой. Книгу также можно отправить боту файлом .txt, .fb2 или .epub.'));
    if (!state.code) {
      children.push(h('button', { type: 'button', className: 'nav-button', disabled: state.codeLoading, onclick: actions.requestCode },
        state.codeLoading ? 'Получаем код…' : 'Привязать Telegram'));
    } else {
      const code = state.code;
      const expiresAt = code.expires_at ? new Date(code.expires_at) : null;
      children.push(h('div', { className: 'settings-code' },
        h('p', null, 'Отправьте боту эту команду:'),
        h('p', null, h('code', { className: 'settings-code-value' }, `/link ${code.code}`)),
        h('p', { className: 'settings-hint' },
          'Можно отправить и просто код — бот поймёт без команды. Код действует до ',
          expiresAt ? expiresAt.toLocaleTimeString() : '—', '.'),
        h('div', { className: 'settings-actions' },
          h('button', { type: 'button', className: 'nav-button', onclick: actions.copyCode }, state.copied ? 'Скопировано' : 'Скопировать команду'),
          code.deep_link ? h('a', { className: 'nav-button secondary', href: code.deep_link, target: '_blank', rel: 'noopener noreferrer' }, 'Открыть бота') : null,
          h('button', { type: 'button', className: 'nav-button secondary', disabled: state.codeLoading, onclick: actions.requestCode }, 'Новый код'),
        ),
        h('p', { className: 'settings-hint' }, 'Страница обновится автоматически, когда бот подтвердит привязку.'),
      ));
    }
  }
  return h('section', { className: 'settings-section' }, children);
}

function selectRow(label, value, options, onChange) {
  return h('p', { className: 'settings-row' },
    h('span', { className: 'settings-label' }, label),
    h('select', { onchange: (e) => onChange(e.target.value) },
      options.map((opt) => h('option', { value: opt.value, selected: opt.value === value }, opt.label)),
    ),
  );
}

function checkboxRow(label, checked, onChange) {
  return h('label', { className: 'settings-checkbox' },
    h('input', { type: 'checkbox', checked, onchange: (e) => onChange(e.target.checked) }),
    label,
  );
}

function rangeRow(label, value, { min, max, step, display }, onChange, valueEl) {
  return h('p', { className: 'settings-row' },
    h('span', { className: 'settings-label' }, label),
    h('input', {
      type: 'range', min: String(min), max: String(max), step: String(step), value: String(value),
      oninput: (e) => {
        const next = Number(e.target.value);
        onChange(next);
        if (valueEl) valueEl.textContent = display(next);
      },
    }),
    h('span', { className: 'settings-value' }, display(value)),
  );
}

function buildStructureSection(state, actions) {
  const s = state; // shorthand
  const children = [
    h('h3', null, 'Разбор предложений'),
    h('p', { className: 'settings-hint' }, 'Бот и сайт могут подсказывать структуру английского предложения: где подлежащее, сказуемое, дополнение и придаточное. Разбор делается локально (spaCy), без внешних сервисов.'),
    s.structureError ? h('div', { className: 'error' }, s.structureError) : null,
  ];
  if (!s.structureSettings) {
    children.push(h('p', null, 'Загрузка…'));
    return h('section', { className: 'settings-section' }, children);
  }
  const displays = s.structureSettings.displays || [];
  const inlineOpts = displays.filter((m) => m.web_inline).map((m) => ({ value: m.id, label: m.label }));
  const inlineWebOpts = displays.filter((m) => m.web_inline).map((m) => ({ value: m.id, label: WEB_INLINE_LABELS[m.id] || m.label }));
  const analysisOpts = displays.filter((m) => m.web_analysis).map((m) => ({ value: m.id, label: m.label }));
  const modelOpts = (s.structureSettings.models || []).map((m) => ({ value: m, label: m }));
  const dictionaries = s.structureSettings.dictionaries || [];
  const dictionaryOpts = [
    { value: '', label: 'Не использовать' },
    ...dictionaries.map((item) => ({
      value: item.slug,
      label: item.version ? `${item.label} — ${item.version}` : item.label,
    })),
  ];

  const telegramGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Telegram (бот)'),
    selectRow('Способ отображения', s.telegramDisplay, inlineOpts, (v) => { s.telegramDisplay = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Смысловые группы (работает параллельно с любым способом)', s.telegramChunks, (v) => { s.telegramChunks = v; s.structureSaved = false; actions.rerender(); }),
    selectRow('Дополнительное пояснение', s.telegramAnalysis, analysisOpts, (v) => { s.telegramAnalysis = v; s.structureSaved = false; actions.rerender(); }),
    structurePreview({ structure: s.previewStructure, display: s.telegramDisplay, analysis: s.telegramAnalysis, chunks: s.telegramChunks, label: 'Пример (Telegram):' }),
  );

  const sparkleVars = [];
  const sparkleCountValue = h('span', { className: 'settings-value' }, String(s.sparkleCount));
  const sparkleIntervalValue = h('span', { className: 'settings-value' }, `${s.sparkleInterval} с`);
  const sparkleDurationValue = h('span', { className: 'settings-value' }, `${Number(s.sparkleDuration).toFixed(1)} с`);
  const sparkleBrightnessValue = h('span', { className: 'settings-value' }, `${s.sparkleBrightness}%`);
  const hoverDurationValue = h('span', { className: 'settings-value' }, `${Number(s.hoverDuration).toFixed(2)} с`);
  const hoverBrightnessValue = h('span', { className: 'settings-value' }, `${s.hoverBrightness}%`);
  const mkRange = (label, value, opts, display, onChange, valueEl) => {
    valueEl.textContent = display(value);
    return h('p', { className: 'settings-row' },
      h('span', { className: 'settings-label' }, label),
      h('input', {
        type: 'range', min: String(opts.min), max: String(opts.max), step: String(opts.step), value: String(value),
        oninput: (e) => { const next = Number(e.target.value); onChange(next); valueEl.textContent = display(next); },
      }),
      valueEl,
    );
  };

  const browserGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Браузер (сайт)'),
    selectRow('Способ отображения', s.webDisplay, inlineWebOpts, (v) => { s.webDisplay = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Смысловые группы (работает параллельно с любым способом)', s.webChunks, (v) => { s.webChunks = v; s.structureSaved = false; actions.rerender(); }),
    selectRow('Дополнительное пояснение', s.webAnalysis, analysisOpts, (v) => { s.webAnalysis = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Выделять предложение по клику (для копирования)', s.webClickSelect, (v) => { s.webClickSelect = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Искры на словах (периодическое вспыхивание)', s.webReadingSparkles, (v) => { s.webReadingSparkles = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Подсветка слов при наведении курсора', s.webReadingHover, (v) => { s.webReadingHover = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Подчёркивать предложение по клику (волнистой чертой)', s.webClickUnderline, (v) => { s.webClickUnderline = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Озвучивать предложение по клику (кнопка 🔊 скрывается)', s.webClickTts, (v) => { s.webClickTts = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Показывать слова на изучении после абзаца (перевод и транскрипция)', s.webStudyWordsAfterParagraph, (v) => { s.webStudyWordsAfterParagraph = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Диалоги в стиле русской типографики (тире вместо кавычек)', s.webRussianDialogues, (v) => { s.webRussianDialogues = v; s.structureSaved = false; actions.rerender(); }),
    h('div', { className: `settings-effects${s.webReadingSparkles ? '' : ' settings-effects-muted'}` },
      mkRange('Слов за вспышку', s.sparkleCount, { min: 1, max: 8, step: 1 }, (v) => String(v), (v) => { s.sparkleCount = v; s.structureSaved = false; }, sparkleCountValue),
      mkRange('Пауза между вспышками', s.sparkleInterval, { min: 1, max: 20, step: 1 }, (v) => `${v} с`, (v) => { s.sparkleInterval = v; s.structureSaved = false; }, sparkleIntervalValue),
      mkRange('Длительность вспышки', s.sparkleDuration, { min: 0.4, max: 4, step: 0.2 }, (v) => `${Number(v).toFixed(1)} с`, (v) => { s.sparkleDuration = v; s.structureSaved = false; }, sparkleDurationValue),
      mkRange('Яркость вспышек', s.sparkleBrightness, { min: 10, max: 100, step: 10 }, (v) => `${v}%`, (v) => { s.sparkleBrightness = v; s.structureSaved = false; }, sparkleBrightnessValue),
    ),
    h('div', { className: `settings-effects${s.webReadingHover ? '' : ' settings-effects-muted'}` },
      mkRange('Плавность подсветки', s.hoverDuration, { min: 0.1, max: 2, step: 0.05 }, (v) => `${Number(v).toFixed(2)} с`, (v) => { s.hoverDuration = v; s.structureSaved = false; }, hoverDurationValue),
      mkRange('Яркость подсветки', s.hoverBrightness, { min: 10, max: 100, step: 10 }, (v) => `${v}%`, (v) => { s.hoverBrightness = v; s.structureSaved = false; }, hoverBrightnessValue),
    ),
    structurePreview({ structure: s.previewStructure, display: s.webDisplay, analysis: s.webAnalysis, chunks: s.webChunks, label: 'Пример (браузер):' }),
  );

  const modelGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Модель разбора (общая для бота и сайта)'),
    selectRow('Модель разбора', s.structureModel, modelOpts, (v) => { s.structureModel = v; s.structureSaved = false; actions.rerender(); }),
  );

  const dictionaryGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Словарь'),
    dictionaries.length
      ? selectRow('Словарь для статей по клику на слово', s.dictionary, dictionaryOpts, (v) => { s.dictionary = v; s.structureSaved = false; actions.rerender(); })
      : h('p', { className: 'settings-hint' }, 'Словари ещё не импортированы.'),
    h('p', { className: 'settings-hint' }, 'Выбранный словарь используется в ридере: клик по слову в карточке перевода открывает словарную статью.'),
  );

  const translationGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Перевод (общий для бота и сайта)'),
    selectRow('Модель перевода', s.translationModel, [
      { value: 'deepseek', label: 'DeepSeek Flash (облако)' },
      { value: 'opus', label: 'OPUS-MT (локально)' },
    ], (v) => { s.translationModel = v; s.structureSaved = false; actions.rerender(); }),
    h('p', { className: 'settings-hint' }, 'Объяснение предложения всегда использует облачную DeepSeek.'),
  );

  const morphologyGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Тренировки (сайт)'),
    selectRow('Ввод морфем', s.morphologyInputMode, [
      { value: 'boundary', label: 'Границы между буквами' },
      { value: 'fields', label: 'Поля с частями слова' },
    ], (v) => { s.morphologyInputMode = v; s.structureSaved = false; actions.rerender(); }),
    h('p', { className: 'settings-hint' }, 'Способ указания морфем в разделе «Тренировки → Морфология».'),
  );

  const activityGroup = h('div', { className: 'settings-group' },
    h('h4', { className: 'settings-subtitle' }, 'Журналы активности (сайт)'),
    checkboxRow('Хранить историю переходов по плиткам (время и ссылка)', s.logTileClicks, (v) => { s.logTileClicks = v; s.structureSaved = false; actions.rerender(); }),
    checkboxRow('Хранить историю поисковых запросов (поисковик, время, запрос)', s.logSearchQueries, (v) => { s.logSearchQueries = v; s.structureSaved = false; actions.rerender(); }),
    h('p', { className: 'settings-hint' }, 'Истории доступны во вкладках «Лог переходов» и «Лог запросов». Пока журнал выключен, новые события не записываются.'),
  );

  children.push(
    telegramGroup, browserGroup, dictionaryGroup, activityGroup, modelGroup, translationGroup, morphologyGroup,
    h('div', { className: 'settings-actions' },
      h('button', { type: 'button', className: 'nav-button', disabled: s.structureSaving, onclick: actions.saveStructureSettings },
        s.structureSaved ? 'Сохранено' : s.structureSaving ? 'Сохраняем…' : 'Сохранить настройки разбора'),
    ),
  );
  return h('section', { className: 'settings-section' }, children);
}

export function renderSettingsTab(root, state, actions, user) {
  root.appendChild(h('section', { className: 'settings-section' },
    h('h3', null, 'Аккаунт'),
    h('p', { className: 'settings-row' },
      h('span', { className: 'settings-label' }, 'Логин'),
      h('span', null, user?.username || ''),
    ),
  ));
  root.appendChild(buildTelegramSection(state, actions, user));
  root.appendChild(buildStructureSection(state, actions));
}
