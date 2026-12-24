"""Editorial Thesis Gate (GOAL_EVIDENCE трек D).

Proposal-гейт для нишевых проектов (corporate-falls): пакет не проходит, если
любое из редакционных полей пустое или является placeholder-текстом.

Поля: editorial_thesis, central_question, business_paradox, economic_mechanism,
causal_hypothesis, counterargument, unique_evidence, visual_explainability,
difference_from_channel.

Поля опциональны в JSON-схеме proposal (чтобы не ломать другие ниши), но
обязательны при применении этого гейта.
"""

from __future__ import annotations

import re
from typing import Any

REQUIRED_EDITORIAL_FIELDS = [
    "editorial_thesis",
    "central_question",
    "business_paradox",
    "economic_mechanism",
    "causal_hypothesis",
    "counterargument",
    "unique_evidence",
    "visual_explainability",
    "difference_from_channel",
]

MIN_LENGTH = 12

# Шаблонные значения, которые считаются placeholder-ом.
_PLACEHOLDER_PATTERNS = [
    r"^\[?\s*плейсхолдер\s*\]?$",
    r"^\[?\s*placeholder\s*\]?$",
    r"^tbd$", r"^todo$", r"^fixme$", r"^n/?a$", r"^none$", r"^null$",
    r"^-+$", r"^\.+$", r"^…$",
    r"^x+$",
    r"^\[.*\]$",          # полностью в квадратных скобках
    r"^<.*>$",            # <...>
    r"^\{\{.*\}\}$",      # {{...}}
    r"^__.*__$",          # __...__
]

_PLACEHOLDER_SUBSTRINGS = [
    "плейсхолдер", "placeholder", "todo", "tbd", "fixme", "заполнить позже",
    "lorem ipsum", "???",
]


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def is_placeholder(value: Any) -> bool:
    """True если значение пустое или шаблонный placeholder-текст."""
    if value is None:
        return True
    if not isinstance(value, str):
        return True
    text = _normalized(value)
    if not text:
        return True
    if len(text) < MIN_LENGTH:
        return True
    for pattern in _PLACEHOLDER_PATTERNS:
        if re.fullmatch(pattern, text):
            return True
    if any(marker in text for marker in _PLACEHOLDER_SUBSTRINGS):
        return True
    # текст из одного повторяющегося символа/слова
    if len(set(re.findall(r"[a-zа-яё0-9]+", text))) <= 1:
        return True
    return False


def validate_editorial_thesis(packet: dict[str, Any]) -> dict[str, Any]:
    """Проверяет редакционные поля proposal-пакета.

    Возвращает {"passed": bool, "missing": [...], "placeholder": [...], "ok": [...]}.
    """
    missing: list[str] = []
    placeholder: list[str] = []
    ok: list[str] = []
    for field_name in REQUIRED_EDITORIAL_FIELDS:
        value = (packet or {}).get(field_name)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(field_name)
        elif is_placeholder(value):
            placeholder.append(field_name)
        else:
            ok.append(field_name)
    return {
        "passed": not missing and not placeholder,
        "missing": missing,
        "placeholder": placeholder,
        "ok": ok,
        "reason": (
            "editorial thesis gate пройден"
            if not missing and not placeholder
            else "editorial thesis gate НЕ пройден: "
            + (f"пусто: {missing}. " if missing else "")
            + (f"placeholder: {placeholder}." if placeholder else "")
        ),
    }


def assert_editorial_thesis(packet: dict[str, Any]) -> None:
    """Бросает ValueError, если гейт не пройден (для использования в оркестрации)."""
    result = validate_editorial_thesis(packet)
    if not result["passed"]:
        raise ValueError(result["reason"])
