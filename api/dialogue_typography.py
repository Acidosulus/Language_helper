"""Приведение английских диалогов к русской типографике.

Английская прямая речь обычно обрамляется кавычками
(``"Hello," said John.``). В русской типографике реплики начинаются
с длинного тире и не заключаются в кавычки:
``— Hello, — said John.``.
"""

import re

_QUOTE_RE = re.compile(r'["“]([^"“”]*)[”"]')
_PUNCT_ONLY_RE = re.compile(r"^[.!?…]+$")
_ENDS_WITH_PUNCT_RE = re.compile(r"[.,;:!?…]$")

_SPEECH_VERBS = (
    "said",
    "says",
    "asked",
    "asks",
    "replied",
    "replies",
    "answered",
    "answers",
    "added",
    "adds",
    "continued",
    "continues",
    "began",
    "begins",
    "exclaimed",
    "exclaims",
    "whispered",
    "whispers",
    "shouted",
    "shouts",
    "cried",
    "cries",
    "called",
    "calls",
    "murmured",
    "murmurs",
    "muttered",
    "mutters",
    "sighed",
    "sighs",
    "laughed",
    "laughs",
    "smiled",
    "smiles",
    "nodded",
    "nods",
    "explained",
    "explains",
    "told",
    "tells",
    "suggested",
    "suggests",
    "agreed",
    "agrees",
    "insisted",
    "insists",
    "wondered",
    "wonders",
    "thought",
    "thinks",
    "admitted",
    "admits",
    "announced",
    "announces",
    "declared",
    "declares",
    "repeated",
    "repeats",
    "responded",
    "responds",
    "snapped",
    "snaps",
    "growled",
    "growls",
    "yelled",
    "yells",
    "screamed",
    "screams",
    "sobbed",
    "sobs",
    "pleaded",
    "pleads",
    "demanded",
    "demands",
)
_SPEECH_VERB_RE = re.compile(
    r"\b(?:" + "|".join(_SPEECH_VERBS) + r")\b", re.IGNORECASE
)


def _has_speech_verb(text: str) -> bool:
    return bool(_SPEECH_VERB_RE.search(text))


def _speech_before_narration(speech: str) -> str:
    """Пунктуация реплики перед словами автора."""
    speech = speech.rstrip()
    if not speech:
        return speech
    if speech.endswith(","):
        return speech
    if speech.endswith("."):
        return speech[:-1] + ","
    if speech.endswith(("?", "!", "…")):
        return speech
    return speech + ","


def _is_dialogue(text: str, matches, lead: str, trail: str) -> bool:
    narration_before = lead.strip()
    starts_quote = not narration_before
    if not starts_quote:
        if not lead.rstrip().endswith((",", ":")):
            return False
        if not _has_speech_verb(narration_before):
            return False

    trail_clean = trail.strip()
    punct_tail = bool(trail_clean and _PUNCT_ONLY_RE.fullmatch(trail_clean))
    if trail_clean and not punct_tail and not starts_quote:
        return False

    for i, match in enumerate(matches):
        speech = match.group(1).strip()
        if i + 1 == len(matches):
            gap = "" if punct_tail else trail_clean
        else:
            gap = text[match.end() : matches[i + 1].start()].strip()
        if not gap:
            continue
        if not _has_speech_verb(gap):
            return False
        if starts_quote and not speech.endswith((",", ".", "?", "!", "…")):
            return False
    return True


def to_russian_dialogue(text: str) -> str:
    """Преобразует английскую прямую речь в русскую типографику."""
    raw = text or ""
    if not _QUOTE_RE.search(raw):
        return raw

    matches = list(_QUOTE_RE.finditer(raw))
    lead = raw[: matches[0].start()]
    trail = raw[matches[-1].end() :]
    if not _is_dialogue(raw, matches, lead, trail):
        return raw

    narration_before = lead.strip()
    starts_quote = not narration_before
    trail_clean = trail.strip()
    punct_tail = (
        trail_clean if _PUNCT_ONLY_RE.fullmatch(trail_clean or "") else ""
    )

    out: list[str] = []
    if not starts_quote:
        out.append(narration_before.rstrip(" ,:;") + ": ")
    for i, match in enumerate(matches):
        speech = match.group(1).strip()
        if i + 1 == len(matches):
            if punct_tail:
                speech += punct_tail
            gap = "" if punct_tail else trail_clean
        else:
            gap = raw[match.end() : matches[i + 1].start()].strip()
        out.append("— ")
        if gap:
            out.append(_speech_before_narration(speech))
            out.append(" — ")
            out.append(gap if _ENDS_WITH_PUNCT_RE.search(gap) else gap + ",")
            out.append(" ")
        else:
            out.append(speech)
    return "".join(out).strip()
