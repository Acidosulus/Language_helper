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
        "accent": "mark",
    },
    "predicate": {
        "label": "сказуемое",
        "short": "сказ.",
        "emoji": "🟩",
        "color": "#43a047",
        "accent": "u",
    },
    "object": {
        "label": "дополнение",
        "short": "доп.",
        "emoji": "🟨",
        "color": "#e0b400",
        "accent": "mark+u",
    },
    "adverbial": {
        "label": "обстоятельство",
        "short": "обст.",
        "emoji": "🟪",
        "color": "#a35de8",
        "accent": "i",
    },
    "clause": {
        "label": "придаточное",
        "short": "прид.",
        "emoji": "🟥",
        "color": "#e05555",
        "accent": "mark+i",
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

# ``web_inline`` — режим рисует само предложение в браузере; ``web_analysis`` —
# режим даёт дополнительное пояснение (дерево/таблица) в окне перевода.
DISPLAY_MODES: list[dict[str, Any]] = [
    {
        "id": "off",
        "label": "Не показывать",
        "web": True,
        "telegram": True,
        "web_inline": True,
        "web_analysis": True,
    },
    {
        "id": "colors",
        "label": "Цвета (виджет)",
        "web": True,
        "telegram": True,
        "web_inline": True,
        "web_analysis": False,
    },
    {
        "id": "emoji",
        "label": "Цветные метки",
        "web": True,
        "telegram": True,
        "web_inline": True,
        "web_analysis": False,
    },
    {
        "id": "labels",
        "label": "Подписи ролей",
        "web": True,
        "telegram": True,
        "web_inline": True,
        "web_analysis": False,
    },
    {
        "id": "marks",
        "label": "Акценты без цвета",
        "web": True,
        "telegram": True,
        "web_inline": True,
        "web_analysis": False,
    },
    {
        "id": "qtree",
        "label": "Дерево вопросов",
        "web": True,
        "telegram": True,
        "web_inline": False,
        "web_analysis": True,
    },
    {
        "id": "tree",
        "label": "Дерево разбора",
        "web": True,
        "telegram": True,
        "web_inline": False,
        "web_analysis": True,
    },
    {
        "id": "table",
        "label": "Таблица ролей",
        "web": True,
        "telegram": True,
        "web_inline": False,
        "web_analysis": True,
    },
    {
        "id": "table_full",
        "label": "Таблица + перевод",
        "web": True,
        "telegram": True,
        "web_inline": False,
        "web_analysis": True,
    },
]

DISPLAY_IDS = {item["id"] for item in DISPLAY_MODES}
WEB_INLINE_IDS = {item["id"] for item in DISPLAY_MODES if item["web_inline"]}
WEB_ANALYSIS_IDS = {
    item["id"] for item in DISPLAY_MODES if item["web_analysis"]
}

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
        group["accent"] = role_def["accent"]
    return groups


def _token_role_label(token) -> str:
    """Русская подпись токена для дерева (без английских dep-тегов)."""
    role = _group_role(token)
    if role:
        return ROLE_DEFS[role]["label"]
    return DEP_LABELS_RU.get(token.dep_, token.dep_)


def _build_tree_data(doc) -> dict[str, Any]:
    """Строит плоское дерево (для Telegram) и строки с ролями (для сайта).

    ``plain`` — текст для ``<pre>`` (Telegram); ``rows`` — список строк,
    каждая строка — список сегментов ``{text, role, color}``, чтобы фронтенд
    мог раскрасить слова по ролям.
    """
    lines: list[str] = []
    rows: list[list[dict[str, Any]]] = []

    def walk(token, prefix: str, is_last: bool) -> None:
        connector = (
            "" if not prefix and not lines else ("└── " if is_last else "├── ")
        )
        role = _group_role(token)
        label = _token_role_label(token)
        lines.append(f"{prefix}{connector}{token.text} [{label}]")

        segments: list[dict[str, Any]] = []
        if prefix:
            segments.append({"text": prefix})
        if connector:
            segments.append({"text": connector})
        segments.append(
            {
                "text": token.text,
                "role": role,
                "color": ROLE_DEFS[role]["color"] if role else None,
            }
        )
        segments.append({"text": f" [{label}]"})
        rows.append(segments)

        children = list(token.children)
        for index, child in enumerate(children):
            walk(
                child,
                prefix + ("    " if is_last else "│   "),
                index == len(children) - 1,
            )

    for sentence in doc.sents:
        walk(sentence.root, "", True)
    return {"plain": "\n".join(lines), "rows": rows}


# --- Смысловые группы (chunks) и дерево вопросов --------------------------

_CLAUSE_DEPS = {"xcomp", "ccomp", "advcl", "acl", "relcl"}

_CONTENT_DEPS = {
    "dobj",
    "obj",
    "iobj",
    "dative",
    "pobj",
    "prep",
    "attr",
    "xcomp",
    "ccomp",
    "advcl",
    "acl",
    "relcl",
    "npadvmod",
}

_DEP_QUESTIONS = {
    "dobj": "что?",
    "obj": "что?",
    "attr": "какой?",
    "iobj": "кому?",
    "dative": "кому?",
    "pobj": "что?",
    "npadvmod": "как? когда? где?",
}

_PREP_QUESTIONS = {
    "to": "кому? куда?",
    "for": "зачем? для кого?",
    "in": "где?",
    "at": "где?",
    "on": "где?",
    "into": "куда?",
    "from": "откуда? от кого?",
    "with": "с кем? с чем?",
    "about": "о чём?",
    "of": "кого? чего?",
    "by": "кем? чем?",
    "after": "когда?",
    "before": "когда?",
    "during": "когда?",
    "under": "где?",
    "over": "где?",
    "through": "через что?",
}

_PHRASE_ROLE_RU = {
    "nsubj": "подлежащее",
    "nsubjpass": "подлежащее (пассив)",
    "csubj": "подлежащее-придаточное",
    "dobj": "прямое дополнение",
    "obj": "дополнение",
    "iobj": "косвенное дополнение",
    "dative": "косвенное дополнение",
    "pobj": "дополнение с предлогом",
    "prep": "дополнение с предлогом",
    "attr": "именная часть сказуемого",
    "xcomp": "инфинитив",
    "ccomp": "придаточное дополнительное",
    "advcl": "обстоятельственное придаточное",
    "acl": "определительное придаточное",
    "relcl": "определительное придаточное",
    "npadvmod": "обстоятельство",
}

_CC_QUESTIONS = {
    "but": "что ещё? (противопоставление)",
    "yet": "что ещё? (противопоставление)",
    "and": "что ещё? (добавление)",
    "or": "что ещё? (выбор)",
    "while": "что ещё? (одновременно)",
}

_SUBJECT_DEPS = {"nsubj", "nsubjpass", "csubj", "csubjpass"}
_PREDICATE_DEPS = {"aux", "auxpass", "neg", "prt"}
_EXCLUDED_FROM_SPAN = {"punct", "advmod"}
_SKIP_CHILD_DEPS = {
    "punct",
    "cc",
    "mark",
    "det",
    "advmod",
    "expl",
    "intj",
}


def _is_verb(token) -> bool:
    return token.pos_ in ("VERB", "AUX")


def _subtree_tokens(token) -> list:
    return sorted(token.subtree, key=lambda item: item.i)


def _span(tokens: Sequence) -> tuple[int, int]:
    return (
        min(token.idx for token in tokens),
        max(token.idx + len(token.text) for token in tokens),
    )


def _subtree_span(token) -> tuple[int, int]:
    return _span(_subtree_tokens(token))


def _core_tokens(token) -> list:
    """Поддерево без пунктуации и наречий: «крупная» смысловая группа."""
    tokens = [
        item
        for item in _subtree_tokens(token)
        if item.dep_ not in _EXCLUDED_FROM_SPAN
    ]
    return tokens or _subtree_tokens(token)


def _core_span(token) -> tuple[int, int]:
    return _span(_core_tokens(token))


def _subject_child(head):
    for child in head.children:
        if child.dep_ in _SUBJECT_DEPS:
            return child
    return None


def _cc_child(head):
    for child in head.children:
        if child.dep_ == "cc":
            return child
    return None


def _subject_question(subject) -> str:
    if subject is None:
        return ""
    if subject.pos_ in ("PRON", "PROPN"):
        return "кто?"
    return "что?"


def _phrase_node(token, sentence: str) -> dict[str, Any]:
    """Обычная (неклаузальная) смысловая группа — всё поддерево."""
    start, end = _core_span(token)

    if token.dep_ == "prep":
        question = _PREP_QUESTIONS.get(token.text.lower(), "уточнение")
        role_label = "дополнение с предлогом"
    else:
        question = _DEP_QUESTIONS.get(token.dep_, "уточнение")
        role_label = _PHRASE_ROLE_RU.get(
            token.dep_, DEP_LABELS_RU.get(token.dep_, token.dep_)
        )

    return {
        "text": sentence[start:end],
        "start": start,
        "end": end,
        "dep": token.dep_,
        "role": _group_role(token),
        "role_label": role_label,
        "question": question,
        "children": [],
        "is_clause": False,
    }


_AUTO_CC = object()


def _clause_node(
    head,
    sentence: str,
    dep: str,
    *,
    parent_word: Optional[str] = None,
    cc=_AUTO_CC,
) -> dict[str, Any]:
    """Клауза: подлежащее + сказуемое + смысловые зависимые."""
    subject = _subject_child(head)
    if cc is _AUTO_CC:
        cc = _cc_child(head)

    predicate_tokens = [head] + [
        child for child in head.children if child.dep_ in _PREDICATE_DEPS
    ]
    predicate_tokens.sort(key=lambda item: item.i)
    pred_start, pred_end = _span(predicate_tokens)
    predicate_text = sentence[pred_start:pred_end]

    subject_text = ""
    if subject is not None:
        subject_start, subject_end = _subtree_span(subject)
        subject_text = sentence[subject_start:subject_end]
    else:
        subject_start = subject_end = pred_start

    start = min(subject_start, pred_start)
    end = max(subject_end, pred_end)
    subtree_start, subtree_end = _core_span(head)

    children: list[dict[str, Any]] = []
    for child in head.children:
        if child is subject or child.dep_ in _PREDICATE_DEPS:
            continue
        if child.dep_ in _SKIP_CHILD_DEPS:
            continue
        if child.dep_ not in _CONTENT_DEPS:
            continue
        if child.dep_ in _CLAUSE_DEPS and _is_verb(child):
            children.append(
                _clause_node(
                    child,
                    sentence,
                    child.dep_,
                    parent_word=head.text,
                )
            )
        else:
            children.append(_phrase_node(child, sentence))
    children.sort(key=lambda node: node["start"])

    if dep == "ROOT":
        question = (
            "кто? что делал(а)?" if subject is not None else "что происходит?"
        )
    elif dep == "conj":
        word = cc.text.lower() if cc is not None else ""
        question = _CC_QUESTIONS.get(word, "что ещё?")
    else:
        question = {
            "xcomp": "что делать?",
            "ccomp": "что?",
            "advcl": "зачем? когда? при каком условии?",
            "acl": "какой?",
            "relcl": "какой?",
        }.get(dep, "что?")

    if dep in ("ROOT", "conj"):
        role_label = "сказуемое"
        predicate_question = "что делал(а)?"
    else:
        role_label = _PHRASE_ROLE_RU.get(dep, DEP_LABELS_RU.get(dep, dep))
        if parent_word:
            role_label = f"{role_label} при {parent_word}"
        predicate_question = question

    return {
        "text": sentence[start:end],
        "start": start,
        "end": end,
        "dep": dep,
        "role": "predicate",
        "role_label": role_label,
        "question": question,
        "subject_text": subject_text,
        "subject_start": subject_start,
        "subject_end": subject_end,
        "subject_question": _subject_question(subject),
        "predicate_text": predicate_text,
        "predicate_start": pred_start,
        "predicate_end": pred_end,
        "predicate_question": predicate_question,
        "subtree_start": subtree_start,
        "subtree_end": subtree_end,
        "cc": cc.text if cc is not None else None,
        "cc_start": cc.idx if cc is not None else None,
        "cc_end": (cc.idx + len(cc.text)) if cc is not None else None,
        "children": children,
        "is_clause": True,
    }


def _clause_heads(doc) -> list:
    heads = [
        token
        for token in doc
        if token.dep_ == "ROOT" or (token.dep_ == "conj" and _is_verb(token))
    ]
    heads.sort(key=lambda token: token.i)
    return heads


def _cc_before(token):
    """spaCy цепляет ``cc`` к первому конъюнкту — берём союз перед ``conj``."""
    candidates = [
        child
        for child in token.head.children
        if child.dep_ == "cc" and child.i < token.i
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda child: child.i)


def _build_phrase_tree(doc, sentence: str) -> list[dict[str, Any]]:
    clauses: list[dict[str, Any]] = []
    for head in _clause_heads(doc):
        if head.dep_ == "conj":
            cc = _cc_before(head)
        else:
            cc = None
        clauses.append(_clause_node(head, sentence, head.dep_, cc=cc))
    return clauses


def _display_spans(clause: dict[str, Any]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    if clause.get("subject_text"):
        spans.append((clause["subject_start"], clause["subject_end"]))
    spans.append((clause["predicate_start"], clause["predicate_end"]))
    for child in clause["children"]:
        if child.get("is_clause"):
            spans.append((child["subtree_start"], child["subtree_end"]))
        else:
            spans.append((child["start"], child["end"]))
    return spans


def _build_chunks(
    clauses: list[dict[str, Any]], sentence: str
) -> list[dict[str, str]]:
    """Последовательность сегментов: [группа] / союз / обычный текст."""
    spans: list[tuple[int, int]] = []
    breaks: list[tuple[int, int]] = []
    for clause in clauses:
        spans.extend(_display_spans(clause))
        if clause.get("cc_start") is not None:
            breaks.append((clause["cc_start"], clause["cc_end"]))

    spans.sort()
    breaks.sort()

    def emit_text(start: int, end: int) -> None:
        cursor = start
        for break_start, break_end in breaks:
            if break_end <= start or break_start >= end:
                continue
            if break_start > cursor:
                segments.append(
                    {"type": "text", "text": sentence[cursor:break_start]}
                )
            segments.append(
                {"type": "cc", "text": sentence[break_start:break_end]}
            )
            cursor = break_end
        if cursor < end:
            segments.append({"type": "text", "text": sentence[cursor:end]})

    segments: list[dict[str, str]] = []
    position = 0
    for start, end in spans:
        if start < position or end <= start:
            continue
        if start > position:
            emit_text(position, start)
        segments.append(
            {
                "type": "chunk",
                "text": sentence[start:end],
                "start": start,
                "end": end,
            }
        )
        position = end
    if position < len(sentence):
        emit_text(position, len(sentence))
    return segments


def _render_phrase_tree(clauses: list[dict[str, Any]]) -> str:
    lines: list[str] = []

    def label(node: dict[str, Any]) -> str:
        return f"{node['text']} — {node['question']}"

    def render_children(children: list[dict[str, Any]], prefix: str) -> None:
        for index, child in enumerate(children):
            last = index == len(children) - 1
            connector = "└── " if last else "├── "
            lines.append(f"{prefix}{connector}{label(child)}")
            child_prefix = prefix + ("    " if last else "│   ")
            render_children(child["children"], child_prefix)

    for index, clause in enumerate(clauses):
        last = index == len(clauses) - 1
        if clause.get("cc"):
            lines.append(clause["cc"])
        if index == 0:
            lines.append(label(clause))
            render_children(clause["children"], "")
        else:
            connector = "└── " if last else "├── "
            lines.append(f"{connector}{label(clause)}")
            render_children(clause["children"], "    " if last else "│   ")
    return "\n".join(lines)


def _flatten_phrases(clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    def walk(node: dict[str, Any]) -> None:
        if not node.get("is_clause"):
            items.append(
                {
                    "text": node["text"],
                    "start": node["start"],
                    "end": node["end"],
                    "dep": node["dep"],
                    "role": node["role"],
                    "role_label": node["role_label"],
                    "question": node["question"],
                }
            )
            return

        if node.get("subject_text"):
            items.append(
                {
                    "text": node["subject_text"],
                    "start": node["subject_start"],
                    "end": node["subject_end"],
                    "dep": "nsubj",
                    "role": "subject",
                    "role_label": "подлежащее",
                    "question": node.get("subject_question") or "кто?",
                }
            )
        items.append(
            {
                "text": node["predicate_text"],
                "start": node["predicate_start"],
                "end": node["predicate_end"],
                "dep": node["dep"],
                "role": "predicate",
                "role_label": node["role_label"],
                "question": node.get("predicate_question") or "что делал(а)?",
            }
        )
        for child in node["children"]:
            walk(child)

    for clause in clauses:
        walk(clause)
    items.sort(key=lambda item: item["start"])
    return items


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
            "tree_rows": [],
            "legend": [],
            "chunks": [],
            "chunk_spans": [],
            "phrase_tree": "",
            "phrases": [],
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
                "role_accent": ROLE_DEFS[role]["accent"] if role else None,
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

    clauses = _build_phrase_tree(doc, clean)
    chunks = _build_chunks(clauses, clean)
    chunk_spans = [
        {"start": segment["start"], "end": segment["end"]}
        for segment in chunks
        if segment.get("type") == "chunk"
    ]
    tree_data = _build_tree_data(doc)

    return {
        "sentence": clean,
        "model": name,
        "tokens": tokens,
        "groups": groups,
        "tree": tree_data["plain"],
        "tree_rows": tree_data["rows"],
        "legend": legend,
        "chunks": chunks,
        "chunk_spans": chunk_spans,
        "phrase_tree": _render_phrase_tree(clauses),
        "phrases": _flatten_phrases(clauses),
    }
