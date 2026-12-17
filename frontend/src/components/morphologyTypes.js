export const MORPHEME_TYPES = [
  { id: 'prefix', label: 'приставка' },
  { id: 'root', label: 'корень' },
  { id: 'suffix', label: 'суффикс' },
  { id: 'ending', label: 'окончание' },
  { id: 'postfix', label: 'постфикс' },
  { id: 'connecting_vowel', label: 'соединительная гласная' },
];

const LABELS = MORPHEME_TYPES.reduce((acc, item) => {
  acc[item.id] = item.label;
  return acc;
}, {});

export function morphemeLabel(id) {
  return LABELS[id] || id;
}

export function renderMorphemes(morphemes) {
  return (morphemes || [])
    .map((item) => `${item.text} (${morphemeLabel(item.type)})`)
    .join(' + ');
}
