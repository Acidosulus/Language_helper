"""Синтаксический разбор предложения без LLM (spaCy).

Модуль отдаёт нейтральную структуру, которую умеют рисовать и Telegram-бот,
и браузерный фронтенд:

- ``tokens`` — слова с POS/dep и русской ролью (для таблиц и подсветки);
- ``groups`` — непрерывные фрагменты с одной ролью (подлежащее, сказуемое,
  дополнение, обстоятельство, придаточное) с char-офсетами;
- ``tree`` — текстовое дерево зависимостей для ``<pre>``;
- ``legend`` — легенда ролей (эмодзи/цвет/подпись).

Модели spaCy выбираются в настройках пользователя. Разбор не кэшируется:
на этапе проверки гипотезы считаем на CPU каждый раз.
"""

import logging
from typing import Any, Optional, Sequence

import spacy
from spacy.util import get_installed_models

from settings import Settings

log = logging.getLogger(__name__)
settings = Settings()

# Роли, которые рисуются в тексте. Более мелкие dep-метки попадают в таблицу
# и дерево, но не разрывают фразу на куски.
ROLE_DEFS: dict[str, dict[str, str]] = {
    "subject": {
        "label": "подлежащее",
        "short": "подл.",
        "emoji": "🟦",
        "color": "#5b8def",
    },
    "predicate": {
        "label": "сказуемое",
        "short": "сказ.",
        "emoji": "🟩",
        "color": "#43a047",
    },
    "object": {
        "label": "дополнение",
        "short": "доп.",
        "emoji": "🟨",
        "color": "#e0b400",
    },
    "adverbial": {
        "label": "обстоятельство",
        "short": "обст.",
        "emoji": "🟪",
        "color": "#a35de8",
    },
    "clause": {
        "label": "придаточное",
        "short": "прид.",
        "emoji": "🟥",
        "color": "#e05555",
    },
}

# Русские названия для подробной таблицы (dep-метки Universal Dependencies).
DEP_LABELS_RU: dict[str, str] = {
    "nsubj": "подлежащее",
    "nsubjpass": "подлежащее (пассив)",
    "csubj": "подлежащее-придаточное",
    "dobj": "прямое дополнение",
    "obj": "дополнение",
    "iobj": "косвенное дополнение",
    "pobj": "дополнение с предлогом",
    "attr": "именная часть сказуемого",
    "amod": "определение",
    "advmod": "обстоятельство",
    "advcl": "обстоятельственное придаточное",
    "ccomp": "придаточное дополнительное",
    "xcomp": "придаточное/инфинитив",
    "acl": "придаточное определительное",
    "relcl": "придаточное определительное",
    "aux": "вспомогательный глагол",
    "auxpass": "вспомогательный глагол (пассив)",
    "neg": "отрицание",
    "cop": "глагол-связка",
    "prep": "предлог",
    "det": "артикль/детерминатив",
    "cc": "сочинительный союз",
    "mark": "подчинительный союз",
    "poss": "притяжательное",
    "compound": "часть сложного слова",
    "nummod": "числительное",
    "conj": "однородный член",
    "appos": "приложение",
    "punct": "пунктуация",
    "ROOT": "корень",
}

# Ядро: эти dep-метки задают роль фрагмента.
_CORE_ROLE: dict[str, str] = {
    "nsubj": "subject",
    "nsubjpass": "subject",
    "csubj": "subject",
    "csubjpass": "subject",
    "ROOT": "predicate",
    "aux": "predicate",
    "auxpass": "predicate",
    "neg": "predicate",
    "cop": "predicate",
    "attr": "predicate",
    "dobj": "object",
    "obj": "object",
    "iobj": "object",
    "pobj": "object",
    "dative": "object",
    "advmod": "adverbial",
    "npadvmod": "adverbial",
    "tmod": "adverbial",
    "advcl": "adverbial",
    "ccomp": "clause",
    "xcomp": "clause",
    "acl": "clause",
    "relcl": "clause",
}

DISPLAY_MODES: list[dict[str, Any]] = [
    {
        "id": "off",
        "label": "Не показывать",
        "web": False,
        "telegram": True,
    },
    {
        "id": "colors",
        "label": "Цвета",
        "web": True,
        # В Telegram нет цвета текста: бот рисует эмодзи-метки.
        "telegram": False,
    },
    {
        "id": "emoji",
        "label": "Цветные метки",
        "web": True,
        "telegram": True,
    },
    {
        "id": "labels",
        "label": "Подписи ролей",
        "web": True,
        "telegram": True,
    },
    {
        "id": "tree",
        "label": "Дерево разбора",
        "web": True,
        "telegram": True,
    },
    {
        "id": "table",
        "label": "Таблица ролей",
        "web": True,
        "telegram": True,
    },
]

DISPLAY_IDS = {item["id"] for item in DISPLAY_MODES}

_nlp_cache: dict[str, Any] = {}


def configured_models() -> list[str]:
    raw = (settings.STRUCTURE_MODELS or "").strip()
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def available_models() -> list[str]:
    """Установленные модели из разрешённого списка (без загрузки пайплайна)."""
    installed = set(get_installed_models())
    return [name for name in configured_models() if name in installed]


def default_model() -> Optional[str]:
    models = available_models()
    return models[0] if models else None


def resolve_model(requested: Optional[str]) -> str:
    models = available_models()
    if not models:
        raise RuntimeError("No spaCy models installed")
    if requested and requested in models:
        return requested
    if requested:
        raise ValueError(f"Model is not available: {requested}")
    return models[0]


def get_nlp(model: str):
    if model not in _nlp_cache:
        _nlp_cache[model] = spacy.load(model, disable=["ner", "lemmatizer"])
    return _nlp_cache[model]


def _group_role(token) -> Optional[str]:
    """Роль токена для раскраски: ядро или ближайший предок-ядро."""
    if token.dep_ == "punct":
        return None
    if token.dep_ in ("advcl", "ccomp", "xcomp", "acl", "relcl"):
        # Глагол придаточного — всё равно сказуемое своей клаузы.
        if token.pos_ in ("VERB", "AUX"):
            return "predicate"
    if token.dep_ == "mark":
        return "adverbial"
    if token.dep_ in _CORE_ROLE:
        if token.dep_ == "ROOT" and token.pos_ not in ("VERB", "AUX"):
            return None
        return _CORE_ROLE[token.dep_]
    if token.dep_ == "prep":
        # Предложная группа — это дополнение/обстоятельство; относим к объекту,
        # если внутри есть pobj.
        if any(child.dep_ == "pobj" for child in token.children):
            return "object"
    for ancestor in token.ancestors:
        role = _CORE_ROLE.get(ancestor.dep_)
        if role:
            if ancestor.dep_ == "ROOT" and ancestor.pos_ not in (
                "VERB",
                "AUX",
            ):
                continue
            return role
    return None


def _build_groups(doc, sentence: str) -> list[dict[str, Any]]:
    tokens = list(doc)
    groups: list[dict[str, Any]] = []
    current: Optional[dict[str, Any]] = None

    for token in tokens:
        role = _group_role(token)
        if role is None:
            if current is not None:
                groups.append(current)
                current = None
            continue
        start = token.idx
        end = token.idx + len(token.text)
        if (
            current is not None
            and current["role"] == role
            and sentence[current["_end"] : start].strip() == ""
        ):
            current["_end"] = end
            current["end"] = end
            current["text"] = sentence[current["start"] : end]
        else:
            if current is not None:
                groups.append(current)
            current = {
                "role": role,
                "start": start,
                "end": end,
                "_end": end,
                "text": sentence[start:end],
            }
    if current is not None:
        groups.append(current)

    for group in groups:
        group.pop("_end", None)
        role_def = ROLE_DEFS[group["role"]]
        group["label"] = role_def["label"]
        group["short"] = role_def["short"]
        group["emoji"] = role_def["emoji"]
        group["color"] = role_def["color"]
    return groups


def _build_tree(doc) -> str:
    lines: list[str] = []

    def role_mark(token) -> str:
        role = _group_role(token)
        if role is None:
            return token.dep_
        return f"{token.dep_}/{ROLE_DEFS[role]['short']}"

    def walk(token, prefix: str, is_last: bool) -> None:
        connector = "" if not prefix and not lines else (
            "└── " if is_last else "├── "
        )
        lines.append(f"{prefix}{connector}{token.text} [{role_mark(token)}]")
        children = list(token.children)
        for index, child in enumerate(children):
            walk(
                child,
                prefix + ("    " if is_last else "│   "),
                index == len(children) - 1,
            )

    for sentence in doc.sents:
        root = sentence.root
        walk(root, "", True)
    return "\n".join(lines)


def parse_sentence(text: str, model: Optional[str] = None) -> dict[str, Any]:
    """Разбирает одно предложение и возвращает нейтральную структуру."""
    clean = text or ""
    if not clean.strip():
        return {
            "sentence": "",
            "model": model or default_model(),
            "tokens": [],
            "groups": [],
            "tree": "",
            "legend": [],
        }

    name = resolve_model(model)
    nlp = get_nlp(name)
    doc = nlp(clean)

    tokens: list[dict[str, Any]] = []
    for token in doc:
        role = _group_role(token)
        tokens.append(
            {
                "text": token.text,
                "start": token.idx,
                "end": token.idx + len(token.text),
                "pos": token.pos_,
                "dep": token.dep_,
                "dep_ru": DEP_LABELS_RU.get(token.dep_, token.dep_),
                "role": role,
                "role_label": ROLE_DEFS[role]["label"] if role else None,
                "role_short": ROLE_DEFS[role]["short"] if role else None,
                "role_emoji": ROLE_DEFS[role]["emoji"] if role else None,
            }
        )

    groups = _build_groups(doc, clean)
    present: Sequence[str] = sorted({group["role"] for group in groups})
    legend = [
        {
            "role": role,
            **ROLE_DEFS[role],
        }
        for role in present
    ]

    return {
        "sentence": clean,
        "model": name,
        "tokens": tokens,
        "groups": groups,
        "tree": _build_tree(doc),
        "legend": legend,
    }
